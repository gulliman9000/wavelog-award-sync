
import sqlite3

from wavelog_award_sync.database import Database


def make_database(tmp_path):
    db = Database(tmp_path / "test_awards.db")
    db.initialize()
    return db


def get_table_names(db):
    with db.session() as connection:
        rows = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            """
        ).fetchall()

    return {row["name"] for row in rows}


def test_database_initializes_metadata_tables(tmp_path):
    db = make_database(tmp_path)

    table_names = get_table_names(db)

    assert {
        "schema_version",
        "submission_batches",
        "submission_items",
    }.issubset(table_names)


def test_database_does_not_create_local_qso_tables(tmp_path):
    db = make_database(tmp_path)

    table_names = get_table_names(db)

    assert "qsos" not in table_names
    assert "award_references" not in table_names
    assert "qso_sources" not in table_names


def test_database_initialization_is_repeatable(tmp_path):
    db = make_database(tmp_path)

    with db.session() as connection:
        cursor = connection.execute(
            """
            INSERT INTO submission_batches (
                award, destination, status
            )
            VALUES (?, ?, ?)
            """,
            ("SOTA", "Manual ADIF Export", "exported"),
        )
        batch_id = cursor.lastrowid

        connection.execute(
            """
            INSERT INTO submission_items (
                batch_id, wavelog_qso_id
            )
            VALUES (?, ?)
            """,
            (batch_id, 1234),
        )

    db.initialize()

    with db.session() as connection:
        batch_count = connection.execute(
            "SELECT COUNT(*) FROM submission_batches"
        ).fetchone()[0]

        item_count = connection.execute(
            "SELECT COUNT(*) FROM submission_items"
        ).fetchone()[0]

    assert batch_count == 1
    assert item_count == 1


def test_submission_item_references_wavelog_qso_id(tmp_path):
    db = make_database(tmp_path)

    with db.session() as connection:
        cursor = connection.execute(
            """
            INSERT INTO submission_batches (
                award, destination, status
            )
            VALUES (?, ?, ?)
            """,
            ("SOTA", "Manual ADIF Export", "draft"),
        )
        batch_id = cursor.lastrowid

        connection.execute(
            """
            INSERT INTO submission_items (
                batch_id, wavelog_qso_id
            )
            VALUES (?, ?)
            """,
            (batch_id, 1234),
        )

    with db.session() as connection:
        row = connection.execute(
            """
            SELECT batch_id, wavelog_qso_id
            FROM submission_items
            WHERE batch_id = ?
            """,
            (batch_id,),
        ).fetchone()

    assert row["batch_id"] == batch_id
    assert row["wavelog_qso_id"] == 1234


def test_duplicate_qso_in_same_batch_is_rejected(tmp_path):
    db = make_database(tmp_path)

    with db.session() as connection:
        cursor = connection.execute(
            """
            INSERT INTO submission_batches (
                award, destination
            )
            VALUES (?, ?)
            """,
            ("SOTA", "Manual ADIF Export"),
        )
        batch_id = cursor.lastrowid

        connection.execute(
            """
            INSERT INTO submission_items (
                batch_id, wavelog_qso_id
            )
            VALUES (?, ?)
            """,
            (batch_id, 1234),
        )

        try:
            connection.execute(
                """
                INSERT INTO submission_items (
                    batch_id, wavelog_qso_id
                )
                VALUES (?, ?)
                """,
                (batch_id, 1234),
            )
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError(
                "Expected duplicate QSO ID in the same batch to fail"
            )


def test_same_qso_can_appear_in_separate_batches(tmp_path):
    db = make_database(tmp_path)

    with db.session() as connection:
        first_batch = connection.execute(
            """
            INSERT INTO submission_batches (award, destination)
            VALUES (?, ?)
            """,
            ("SOTA", "Manual ADIF Export"),
        ).lastrowid

        second_batch = connection.execute(
            """
            INSERT INTO submission_batches (award, destination)
            VALUES (?, ?)
            """,
            ("SOTA", "Manual ADIF Export"),
        ).lastrowid

        connection.execute(
            """
            INSERT INTO submission_items (batch_id, wavelog_qso_id)
            VALUES (?, ?)
            """,
            (first_batch, 1234),
        )

        connection.execute(
            """
            INSERT INTO submission_items (batch_id, wavelog_qso_id)
            VALUES (?, ?)
            """,
            (second_batch, 1234),
        )

    with db.session() as connection:
        count = connection.execute(
            """
            SELECT COUNT(*)
            FROM submission_items
            WHERE wavelog_qso_id = ?
            """,
            (1234,),
        ).fetchone()[0]

    assert count == 2


def test_submission_item_requires_existing_batch(tmp_path):
    db = make_database(tmp_path)

    with db.session() as connection:
        try:
            connection.execute(
                """
                INSERT INTO submission_items (
                    batch_id, wavelog_qso_id
                )
                VALUES (?, ?)
                """,
                (999, 1234),
            )
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError(
                "Expected foreign key constraint to reject missing batch"
            )


def test_database_creates_missing_parent_directory(tmp_path):
    database_path = tmp_path / "new_folder" / "nested" / "awards.db"

    db = Database(database_path)
    db.initialize()

    assert database_path.exists()
    assert database_path.parent.is_dir()

    with db.session() as connection:
        result = connection.execute(
            "SELECT version FROM schema_version"
        ).fetchone()

    assert result["version"] == 1
