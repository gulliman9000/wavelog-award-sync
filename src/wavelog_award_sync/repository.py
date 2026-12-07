
import sqlite3
from dataclasses import dataclass

from .database import Database
from .models import AwardReferences, ClassifiedQSO, QSO
from .reconciliation import qso_identity, reconcile_qsos

@dataclass
class ImportResult:
    """Outcome of importing one QSO."""

    status: str
    qso_id: int | None = None
    message: str = ""
    conflicts: tuple[str, ...] = ()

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
    
    def import_qso(
        self,
        classified: ClassifiedQSO,
        source: str,
        source_record_id: str | None = None,
    ) -> ImportResult:
        """
        Import a QSO atomically.

        Matches existing QSOs, reconciles award references, records the
        source, and inserts new QSOs when no match exists.
        """
        source = source.strip().upper()

        if not source:
            raise ValueError("Source must not be empty.")

        identity = qso_identity(classified)

        with self.database.session() as connection:

            # First check whether this exact source record was imported
            # previously, even if it is now associated with another QSO.
            if source_record_id is not None:
                existing_source = connection.execute(
                    """
                    SELECT qso_id
                    FROM qso_sources
                    WHERE source = ? AND source_record_id = ?
                    """,
                    (source, source_record_id),
                ).fetchone()

                if existing_source:
                    return ImportResult(
                        status="already_imported",
                        qso_id=existing_source["qso_id"],
                        message="This source record has already been imported.",
                    )

            # Find all possible matches within the same minute.
            candidates = connection.execute(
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

            duplicate_matches = []
            conflicts = []

            for candidate in candidates:

                # Reconstruct the existing QSO's identity fields.
                existing_qso = QSO(
                    fields={
                        "CALL": candidate["callsign"],
                        "QSO_DATE": candidate["qso_date"],
                        "TIME_ON": candidate["time_on"],
                        "BAND": candidate["band"],
                        "MODE": candidate["mode"],
                        "FREQ": candidate["frequency"] or "",
                    },
                    raw_adif=candidate["raw_adif"],
                )

                # Load the award references already stored for this QSO.
                reference_rows = connection.execute(
                    """
                    SELECT award, hunter_reference, activator_reference
                    FROM award_references
                    WHERE qso_id = ?
                    """,
                    (candidate["id"],),
                ).fetchall()

                existing_awards = {
                    row["award"]: AwardReferences(
                        hunter=row["hunter_reference"],
                        activator=row["activator_reference"],
                    )
                    for row in reference_rows
                }

                existing_classified = ClassifiedQSO(
                    qso=existing_qso,
                    awards=existing_awards,
                )

                reconciliation = reconcile_qsos(
                    existing_classified,
                    classified,
                )

                if reconciliation.status == "duplicate":
                    duplicate_matches.append(
                        (candidate["id"], reconciliation)
                    )

                elif reconciliation.status == "conflict":
                    conflicts.extend(
                        str(item)
                        for item in reconciliation.conflicts
                    )

            # Never guess if multiple existing QSOs could be the match.
            if conflicts or len(duplicate_matches) > 1:
                if len(duplicate_matches) > 1:
                    conflicts.append(
                        "More than one existing QSO matches this contact."
                    )

                return ImportResult(
                    status="conflict",
                    message="QSO import requires manual review.",
                    conflicts=tuple(conflicts),
                )

            if len(duplicate_matches) == 1:
                qso_id, reconciliation = duplicate_matches[0]
                merged = reconciliation.merged

                if merged is None:
                    raise RuntimeError(
                        "Duplicate reconciliation returned no merged QSO."
                    )

                # Merge award references without overwriting existing ones.
                for award, incoming in merged.awards.items():
                    existing = connection.execute(
                        """
                        SELECT id, hunter_reference, activator_reference
                        FROM award_references
                        WHERE qso_id = ? AND award = ?
                        """,
                        (qso_id, award),
                    ).fetchone()

                    if existing is None:
                        connection.execute(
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
                        continue

                    old_hunter = existing["hunter_reference"]
                    old_activator = existing["activator_reference"]

                    if (
                        old_hunter
                        and incoming.hunter
                        and old_hunter.strip().upper()
                        != incoming.hunter.strip().upper()
                    ):
                        raise RuntimeError(
                            f"{award} hunter reference changed during import."
                        )

                    if (
                        old_activator
                        and incoming.activator
                        and old_activator.strip().upper()
                        != incoming.activator.strip().upper()
                    ):
                        raise RuntimeError(
                            f"{award} activator reference changed during import."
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

                # Record this source against the matched QSO.
                source_exists = connection.execute(
                    """
                    SELECT 1
                    FROM qso_sources
                    WHERE qso_id = ?
                      AND source = ?
                      AND (
                          source_record_id = ?
                          OR source_record_id IS NULL
                      )
                    """,
                    (qso_id, source, source_record_id),
                ).fetchone()

                # Record this source against the matched QSO.
                if source_record_id is None:
                    source_exists = connection.execute(
                        """
                        SELECT 1
                        FROM qso_sources
                        WHERE qso_id = ?
                          AND source = ?
                          AND source_record_id IS NULL
                        """,
                        (qso_id, source),
                    ).fetchone()

                    if not source_exists:
                        connection.execute(
                            """
                            INSERT INTO qso_sources (
                                qso_id,
                                source,
                                source_record_id
                            )
                            VALUES (?, ?, NULL)
                            """,
                            (qso_id, source),
                        )

                else:
                    connection.execute(
                        """
                        INSERT OR IGNORE INTO qso_sources (
                            qso_id,
                            source,
                            source_record_id
                        )
                        VALUES (?, ?, ?)
                        """,
                        (qso_id, source, source_record_id),
                    )

                return ImportResult(
                    status="duplicate",
                    qso_id=qso_id,
                    message="Existing QSO matched; award references merged.",
                )

            # No matching QSO: insert a new one.
            qso = classified.qso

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

            qso_id = cursor.lastrowid

            # Save all award references for the new QSO.
            for award, references in classified.awards.items():
                connection.execute(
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
                        references.hunter,
                        references.activator,
                    ),
                )

            connection.execute(
                """
                INSERT INTO qso_sources (
                    qso_id,
                    source,
                    source_record_id
                )
                VALUES (?, ?, ?)
                """,
                (qso_id, source, source_record_id),
            )

            return ImportResult(
                status="imported",
                qso_id=qso_id,
                message="New QSO imported successfully.",
            )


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
