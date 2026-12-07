
import sqlite3

from .database import Database


class AwardRepository:
    """Manage submission metadata without storing QSO records."""

    VALID_AWARDS = {"WWFF", "POTA", "SOTA"}
    VALID_STATUSES = {"draft", "exported", "submitted", "failed"}

    def __init__(self, database: Database):
        self.database = database

    def create_submission_batch(
        self,
        award: str,
        destination: str,
        status: str = "draft",
        notes: str | None = None,
    ) -> int:
        """Create a submission batch and return its ID."""

        award = award.strip().upper()
        destination = destination.strip()
        status = status.strip().lower()

        if award not in self.VALID_AWARDS:
            raise ValueError("Unsupported award.")

        if not destination:
            raise ValueError("Destination must not be empty.")

        if status not in self.VALID_STATUSES:
            raise ValueError("Invalid submission status.")

        with self.database.session() as connection:
            cursor = connection.execute(
                """
                INSERT INTO submission_batches (
                    award,
                    destination,
                    status,
                    notes
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    award,
                    destination,
                    status,
                    notes.strip() if notes else None,
                ),
            )

            return cursor.lastrowid

    def add_submission_item(
        self,
        batch_id: int,
        wavelog_qso_id: int,
    ) -> bool:
        """
        Add a Wavelog QSO ID to a batch.

        Returns False if that QSO is already in the same batch.
        """

        if (
            not isinstance(wavelog_qso_id, int)
            or isinstance(wavelog_qso_id, bool)
            or wavelog_qso_id <= 0
        ):
            raise ValueError("Invalid Wavelog QSO ID.")

        with self.database.session() as connection:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO submission_items (
                    batch_id,
                    wavelog_qso_id
                )
                VALUES (?, ?)
                """,
                (batch_id, wavelog_qso_id),
            )

            return cursor.rowcount == 1

    def get_previously_exported_qso_ids(
        self,
        award: str,
        destination: str,
    ) -> set[int]:
        """
        Return QSO IDs previously exported or submitted
        for this particular award and destination.

        Draft and failed batches are not considered completed exports.
        """

        award = award.strip().upper()
        destination = destination.strip()

        if award not in self.VALID_AWARDS:
            raise ValueError("Unsupported award.")

        if not destination:
            raise ValueError("Destination must not be empty.")

        with self.database.session() as connection:
            rows = connection.execute(
                """
                SELECT DISTINCT si.wavelog_qso_id
                FROM submission_items si
                JOIN submission_batches sb
                    ON sb.id = si.batch_id
                WHERE sb.award = ?
                  AND sb.destination = ?
                  AND sb.status IN ('exported', 'submitted')
                """,
                (award, destination),
            ).fetchall()

        return {row["wavelog_qso_id"] for row in rows}

    def update_submission_batch_status(
        self,
        batch_id: int,
        status: str,
        external_id: str | None = None,
        notes: str | None = None,
    ) -> None:
        """Update a batch status and its corresponding timestamp."""

        status = status.strip().lower()

        if status not in self.VALID_STATUSES:
            raise ValueError("Invalid submission status.")

        timestamp_column = {
            "exported": "exported_at",
            "submitted": "submitted_at",
        }.get(status)

        with self.database.session() as connection:
            if timestamp_column:
                cursor = connection.execute(
                    f"""
                    UPDATE submission_batches
                    SET status = ?,
                        {timestamp_column} = strftime(
                            '%Y-%m-%dT%H:%M:%SZ', 'now'
                        ),
                        external_id = COALESCE(?, external_id),
                        notes = COALESCE(?, notes)
                    WHERE id = ?
                    """,
                    (
                        status,
                        external_id,
                        notes,
                        batch_id,
                    ),
                )
            else:
                cursor = connection.execute(
                    """
                    UPDATE submission_batches
                    SET status = ?,
                        external_id = COALESCE(?, external_id),
                        notes = COALESCE(?, notes)
                    WHERE id = ?
                    """,
                    (
                        status,
                        external_id,
                        notes,
                        batch_id,
                    ),
                )

            if cursor.rowcount != 1:
                raise ValueError("Submission batch does not exist.")

    def get_submission_batch(
        self,
        batch_id: int,
    ) -> sqlite3.Row | None:
        """Retrieve a submission batch by its ID."""

        with self.database.session() as connection:
            return connection.execute(
                """
                SELECT *
                FROM submission_batches
                WHERE id = ?
                """,
                (batch_id,),
            ).fetchone()

    def list_submission_batches(
        self,
        award: str | None = None,
        destination: str | None = None,
    ) -> list[sqlite3.Row]:
        """List submission batches with optional filters."""

        query = "SELECT * FROM submission_batches WHERE 1 = 1"
        parameters = []

        if award is not None:
            award = award.strip().upper()

            if award not in self.VALID_AWARDS:
                raise ValueError("Unsupported award.")

            query += " AND award = ?"
            parameters.append(award)

        if destination is not None:
            destination = destination.strip()

            if not destination:
                raise ValueError("Destination must not be empty.")

            query += " AND destination = ?"
            parameters.append(destination)

        query += " ORDER BY created_at DESC, id DESC"

        with self.database.session() as connection:
            return connection.execute(
                query,
                parameters,
            ).fetchall()
