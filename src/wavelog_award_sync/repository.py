
import sqlite3

from .database import Database
from .models import ClassifiedQSO
from .reconciliation import qso_identity


class AwardReferenceConflict(Exception):
    """Raised when two sources disagree about an award reference."""


class AwardRepository:
    """Application-level operations for the award synchronisation database."""

    def __init__(self, database: Database):
        self.database = database

    def find_qso_candidates(
        self,
        classified: ClassifiedQSO,
    ) -> list[sqlite3.Row]:
        """
        Find contacts with matching identity fields to the same minute.

        Seconds are deliberately not filtered here. The reconciliation
        layer decides whether the candidate is actually the same contact.
        """
        identity = qso_identity(classified)

        with self.database.session() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM qsos
                WHERE callsign = ?
                  AND qso_date = ?
                  AND substr(time_on, 1, 4) = ?
                  AND lower(band) = ?
                  AND upper(mode) = ?
                ORDER BY id
                """,
                (
                    identity.callsign,
                    identity.qso_date,
                    identity.time_minute,
                    identity.band,
                    identity.mode,
                ),
            ).fetchall()

        return rows

    def create_qso(self, classified: ClassifiedQSO) -> int:
        """Insert a new contact and return its database ID."""
        identity = qso_identity(classified)
        qso = classified.qso

        with self.database.session() as connection:
            cursor = connection.execute(
                """
                INSERT INTO qsos (
                    callsign,
                    qso_date,
                    time_on,
                    band,
                    mode,
                    frequency,
                    raw_adif
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    identity.callsign,
                    identity.qso_date,
                    qso.time_on,
                    identity.band,
                    identity.mode,
                    qso.frequency or None,
                    qso.raw_adif,
                ),
            )

            return cursor.lastrowid

    def record_source(
        self,
        qso_id: int,
        source: str,
        source_record_id: str | None = None,
    ) -> bool:
        """
        Record where a QSO came from.

        Returns False if that exact source record was already recorded.
        """
        if not source.strip():
            raise ValueError("Source must not be empty.")

        with self.database.session() as connection:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO qso_sources (
                    qso_id,
                    source,
                    source_record_id
                )
                VALUES (?, ?, ?)
                """,
                (qso_id, source.strip().upper(), source_record_id),
            )

            return cursor.rowcount == 1

    def save_award_references(
        self,
        qso_id: int,
        classified: ClassifiedQSO,
    ) -> dict[str, int]:
        """
        Save award references without overwriting conflicting values.

        Missing references can be filled from another source. Different
        non-empty references raise AwardReferenceConflict.
        """
        reference_ids = {}

        with self.database.session() as connection:
            for award, incoming in classified.awards.items():
                existing = connection.execute(
                    """
                    SELECT id, hunter_reference, activator_reference
                    FROM award_references
                    WHERE qso_id = ? AND award = ?
                    """,
                    (qso_id, award),
                ).fetchone()

                if existing is None:
                    cursor = connection.execute(
                        """
                        INSERT INTO award_references (
                            qso_id,
                            award,
                            hunter_reference,
                            activator_reference
                        )
                        VALUES (?, ?, ?, ?)
                        """,
                        (
                            qso_id,
                            award,
                            incoming.hunter,
                            incoming.activator,
                        ),
                    )

                    reference_ids[award] = cursor.lastrowid
                    continue

                old_hunter = existing["hunter_reference"]
                old_activator = existing["activator_reference"]

                if (
                    old_hunter
                    and incoming.hunter
                    and old_hunter.upper() != incoming.hunter.upper()
                ):
                    raise AwardReferenceConflict(
                        f"{award} hunter reference conflict: "
                        f"{old_hunter} vs {incoming.hunter}"
                    )

                if (
                    old_activator
                    and incoming.activator
                    and old_activator.upper() != incoming.activator.upper()
                ):
                    raise AwardReferenceConflict(
                        f"{award} activator reference conflict: "
                        f"{old_activator} vs {incoming.activator}"
                    )

                connection.execute(
                    """
                    UPDATE award_references
                    SET hunter_reference = COALESCE(
                            hunter_reference, ?
                        ),
                        activator_reference = COALESCE(
                            activator_reference, ?
                        ),
                        updated_at = strftime(
                            '%Y-%m-%dT%H:%M:%SZ', 'now'
                        )
                    WHERE id = ?
                    """,
                    (
                        incoming.hunter,
                        incoming.activator,
                        existing["id"],
                    ),
                )

                reference_ids[award] = existing["id"]

        return reference_ids

    def create_submission_batch(
        self,
        award: str,
        destination: str,
        activation_id: int | None = None,
        status: str = "draft",
    ) -> int:
        """Create an award submission or export batch."""
        with self.database.session() as connection:
            cursor = connection.execute(
                """
                INSERT INTO submission_batches (
                    award,
                    destination,
                    activation_id,
                    status
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    award.strip().upper(),
                    destination.strip(),
                    activation_id,
                    status,
                ),
            )

            return cursor.lastrowid

    def add_submission_item(
        self,
        batch_id: int,
        award_reference_id: int,
    ) -> None:
        """Add an award qualification to a submission batch."""
        with self.database.session() as connection:
            connection.execute(
                """
                INSERT INTO submission_items (
                    batch_id,
                    award_reference_id
                )
                VALUES (?, ?)
                """,
                (batch_id, award_reference_id),
            )
