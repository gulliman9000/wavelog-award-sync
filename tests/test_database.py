
import sqlite3

import pytest

from wavelog_award_sync.database import Database


def make_database(tmp_path):
    db = Database(tmp_path / "test_awards.db")
    db.initialize()
    return db


def test_database_initializes_all_tables(tmp_path):
    db = make_database(tmp_path)

    with db.session() as connection:
        rows = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            """
        ).fetchall()

    table_names = {row["name"] for row in rows}

    assert {
        "schema_version",
        "qsos",
        "activations",
        "award_references",
        "qso_sources",
        "submission_batches",
        "submission_items",
    }.issubset(table_names)


def test_database_initialization_is_repeatable(tmp_path):
    db = make_database(tmp_path)

    # Initialising an existing database must not destroy its data.
    with db.session() as connection:
        connection.execute(
            """
            INSERT INTO qsos (
                callsign, qso_date, time_on, band, mode, raw_adif
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("VK2IO", "20261205", "082000", "40m", "SSB", "<EOR>"),
        )

    db.initialize()

    with db.session() as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM qsos"
        ).fetchone()[0]

    assert count == 1


def test_database_stores_qso_and_award_reference(tmp_path):
    db = make_database(tmp_path)

    with db.session() as connection:
        cursor = connection.execute(
            """
            INSERT INTO qsos (
                callsign, qso_date, time_on, band, mode, frequency, raw_adif
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "VK2IO",
                "20261205",
                "082000",
                "40m",
                "SSB",
                "7.144",
                "<CALL:5>VK2IO<EOR>",
            ),
        )
        qso_id = cursor.lastrowid

        connection.execute(
            """
            INSERT INTO award_references (
                qso_id, award, hunter_reference, activator_reference
            )
            VALUES (?, ?, ?, ?)
            """,
            (qso_id, "WWFF", "VKFF-6670", "VKFF-1234"),
        )

    with db.session() as connection:
        row = connection.execute(
            """
            SELECT q.callsign, a.award,
                   a.hunter_reference, a.activator_reference
            FROM qsos q
            JOIN award_references a ON a.qso_id = q.id
            WHERE q.id = ?
            """,
            (qso_id,),
        ).fetchone()

    assert row["callsign"] == "VK2IO"
    assert row["award"] == "WWFF"
    assert row["hunter_reference"] == "VKFF-6670"
    assert row["activator_reference"] == "VKFF-1234"


def test_activation_and_submission_batch_relationships(tmp_path):
    db = make_database(tmp_path)

    with db.session() as connection:
        activation_cursor = connection.execute(
            """
            INSERT INTO activations (award, reference, start_date)
            VALUES (?, ?, ?)
            """,
            ("WWFF", "VKFF-1234", "20261205"),
        )
        activation_id = activation_cursor.lastrowid

        qso_cursor = connection.execute(
            """
            INSERT INTO qsos (
                callsign, qso_date, time_on, band, mode, raw_adif
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("VK2IO", "20261205", "082000", "40m", "SSB", "<EOR>"),
        )
        qso_id = qso_cursor.lastrowid

        reference_cursor = connection.execute(
            """
            INSERT INTO award_references (
                qso_id, award, activator_reference, activation_id
            )
            VALUES (?, ?, ?, ?)
            """,
            (qso_id, "WWFF", "VKFF-1234", activation_id),
        )
        reference_id = reference_cursor.lastrowid

        batch_cursor = connection.execute(
            """
            INSERT INTO submission_batches (
                award, destination, activation_id, status
            )
            VALUES (?, ?, ?, ?)
            """,
            ("WWFF", "On The Air", activation_id, "exported"),
        )
        batch_id = batch_cursor.lastrowid

        connection.execute(
            """
            INSERT INTO submission_items (batch_id, award_reference_id)
            VALUES (?, ?)
            """,
            (batch_id, reference_id),
        )

    with db.session() as connection:
        row = connection.execute(
            """
            SELECT b.status, b.award, a.reference, ar.activator_reference
            FROM submission_batches b
            JOIN activations a ON a.id = b.activation_id
            JOIN submission_items si ON si.batch_id = b.id
            JOIN award_references ar ON ar.id = si.award_reference_id
            WHERE b.id = ?
            """,
            (batch_id,),
        ).fetchone()

    assert row["status"] == "exported"
    assert row["award"] == "WWFF"
    assert row["reference"] == "VKFF-1234"
    assert row["activator_reference"] == "VKFF-1234"


def test_duplicate_award_reference_is_rejected(tmp_path):
    db = make_database(tmp_path)

    with db.session() as connection:
        cursor = connection.execute(
            """
            INSERT INTO qsos (
                callsign, qso_date, time_on, band, mode, raw_adif
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("VK2IO", "20261205", "082000", "40m", "SSB", "<EOR>"),
        )
        qso_id = cursor.lastrowid

        connection.execute(
            """
            INSERT INTO award_references (
                qso_id, award, hunter_reference
            )
            VALUES (?, ?, ?)
            """,
            (qso_id, "WWFF", "VKFF-6670"),
        )

        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO award_references (
                    qso_id, award, hunter_reference
                )
                VALUES (?, ?, ?)
                """,
                (qso_id, "WWFF", "VKFF-1829"),
            )


def test_award_reference_requires_at_least_one_role(tmp_path):
    db = make_database(tmp_path)

    with db.session() as connection:
        cursor = connection.execute(
            """
            INSERT INTO qsos (
                callsign, qso_date, time_on, band, mode, raw_adif
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("VK2IO", "20261205", "082000", "40m", "SSB", "<EOR>"),
        )
        qso_id = cursor.lastrowid

        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO award_references (qso_id, award)
                VALUES (?, ?)
                """,
                (qso_id, "WWFF"),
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
