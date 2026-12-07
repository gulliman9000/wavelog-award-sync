
from dataclasses import dataclass

from .database import Database


AWARDS = ("WWFF", "POTA", "SOTA")


@dataclass
class DatabaseStatus:
    """Summary of the award database contents."""

    total_qsos: int
    hunter_references: dict[str, int]
    activator_references: dict[str, int]
    assigned_activator_references: dict[str, int]
    unassigned_activator_references: dict[str, int]
    activations: dict[str, int]
    submission_batches: dict[str, dict[str, int]]


def get_database_status(database: Database) -> DatabaseStatus:
    """Read database statistics without modifying any records."""

    hunter_references = {award: 0 for award in AWARDS}
    activator_references = {award: 0 for award in AWARDS}
    assigned_activator_references = {award: 0 for award in AWARDS}
    unassigned_activator_references = {award: 0 for award in AWARDS}
    activations = {award: 0 for award in AWARDS}
    submission_batches = {
        award: {} for award in AWARDS
    }

    with database.session() as connection:
        total_qsos = connection.execute(
            "SELECT COUNT(*) FROM qsos"
        ).fetchone()[0]

        rows = connection.execute(
            """
            SELECT
                award,
                COUNT(hunter_reference) AS hunter_count,
                COUNT(activator_reference) AS activator_count
            FROM award_references
            GROUP BY award
            """
        ).fetchall()

        for row in rows:
            hunter_references[row["award"]] = row["hunter_count"]
            activator_references[row["award"]] = row["activator_count"]

        rows = connection.execute(
            """
            SELECT
                award,
                COUNT(
                    CASE
                        WHEN activator_reference IS NOT NULL
                         AND activation_id IS NOT NULL
                        THEN 1
                    END
                ) AS assigned_count,
                COUNT(
                    CASE
                        WHEN activator_reference IS NOT NULL
                         AND activation_id IS NULL
                        THEN 1
                    END
                ) AS unassigned_count
            FROM award_references
            GROUP BY award
            """
        ).fetchall()

        for row in rows:
            assigned_activator_references[row["award"]] = (
                row["assigned_count"]
            )
            unassigned_activator_references[row["award"]] = (
                row["unassigned_count"]
            )

        rows = connection.execute(
            """
            SELECT award, COUNT(*) AS activation_count
            FROM activations
            GROUP BY award
            """
        ).fetchall()

        for row in rows:
            activations[row["award"]] = row["activation_count"]

        rows = connection.execute(
            """
            SELECT award, status, COUNT(*) AS batch_count
            FROM submission_batches
            GROUP BY award, status
            """
        ).fetchall()

        for row in rows:
            submission_batches[row["award"]][row["status"]] = (
                row["batch_count"]
            )

    return DatabaseStatus(
        total_qsos=total_qsos,
        hunter_references=hunter_references,
        activator_references=activator_references,
        assigned_activator_references=assigned_activator_references,
        unassigned_activator_references=unassigned_activator_references,
        activations=activations,
        submission_batches=submission_batches,
    )
