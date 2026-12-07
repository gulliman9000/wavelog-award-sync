
from wavelog_award_sync.database import Database
from wavelog_award_sync.status import get_database_status


def make_database(tmp_path):
    db = Database(tmp_path / "test_status.db")
    db.initialize()
    return db


def test_empty_database_status(tmp_path):
    db = make_database(tmp_path)

    status = get_database_status(db)

    assert status.total_qsos == 0
    assert status.hunter_references == {
        "WWFF": 0,
        "POTA": 0,
        "SOTA": 0,
    }
    assert status.activator_references == {
        "WWFF": 0,
        "POTA": 0,
        "SOTA": 0,
    }
    assert status.activations == {
        "WWFF": 0,
        "POTA": 0,
        "SOTA": 0,
    }
    assert status.submission_batches == {
        "WWFF": {},
        "POTA": {},
        "SOTA": {},
    }


def test_counts_hunter_and_activator_references(tmp_path):
    db = make_database(tmp_path)

    with db.session() as connection:
        connection.execute(
            """
            INSERT INTO qsos (
                callsign, qso_date, time_on, band, mode, raw_adif
            )
            VALUES ('VK2ABC', '20261201', '1000', '40m', 'SSB', '<EOR>')
            """
        )

        qso_id = connection.execute(
            "SELECT id FROM qsos"
        ).fetchone()["id"]

        connection.executemany(
            """
            INSERT INTO award_references (
                qso_id, award, hunter_reference, activator_reference
            )
            VALUES (?, ?, ?, ?)
            """,
            [
                (qso_id, "WWFF", "VKFF-1234", None),
                (qso_id, "POTA", "VK-1234", "VK-5678"),
                (qso_id, "SOTA", None, "VK3/XX-001"),
            ],
        )

    status = get_database_status(db)

    assert status.hunter_references == {
        "WWFF": 1,
        "POTA": 1,
        "SOTA": 0,
    }
    assert status.activator_references == {
        "WWFF": 0,
        "POTA": 1,
        "SOTA": 1,
    }


def test_counts_activations_by_award(tmp_path):
    db = make_database(tmp_path)

    with db.session() as connection:
        connection.executemany(
            """
            INSERT INTO activations (
                award, reference, start_date
            )
            VALUES (?, ?, ?)
            """,
            [
                ("WWFF", "VKFF-1234", "20261201"),
                ("WWFF", "VKFF-5678", "20261202"),
                ("POTA", "VK-1234", "20261201"),
            ],
        )

    status = get_database_status(db)

    assert status.activations == {
        "WWFF": 2,
        "POTA": 1,
        "SOTA": 0,
    }


def test_counts_submission_batches_by_award_and_status(tmp_path):
    db = make_database(tmp_path)

    with db.session() as connection:
        connection.executemany(
            """
            INSERT INTO submission_batches (
                award, destination, status
            )
            VALUES (?, ?, ?)
            """,
            [
                ("WWFF", "WWFF", "draft"),
                ("WWFF", "WWFF", "submitted"),
                ("POTA", "POTA", "failed"),
                ("POTA", "POTA", "draft"),
            ],
        )

    status = get_database_status(db)

    assert status.submission_batches == {
        "WWFF": {
            "draft": 1,
            "submitted": 1,
        },
        "POTA": {
            "draft": 1,
            "failed": 1,
        },
        "SOTA": {},
    }


def test_status_reports_total_qsos(tmp_path):
    db = make_database(tmp_path)

    with db.session() as connection:
        connection.executemany(
            """
            INSERT INTO qsos (
                callsign, qso_date, time_on, band, mode, raw_adif
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                ("VK2ABC", "20261201", "1000", "40m", "SSB", "<EOR>"),
                ("VK3XYZ", "20261201", "1015", "20m", "FT8", "<EOR>"),
                ("VK4DEF", "20261202", "1100", "15m", "FT8", "<EOR>"),
            ],
        )

    status = get_database_status(db)

    assert status.total_qsos == 3


def test_status_does_not_modify_database(tmp_path):
    db = make_database(tmp_path)

    with db.session() as connection:
        connection.execute(
            """
            INSERT INTO qsos (
                callsign, qso_date, time_on, band, mode, raw_adif
            )
            VALUES ('VK2ABC', '20261201', '1000', '40m', 'SSB', '<EOR>')
            """
        )

    get_database_status(db)

    with db.session() as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM qsos"
        ).fetchone()[0]

    assert count == 1



def test_counts_assigned_and_unassigned_activator_references(tmp_path):
    db = make_database(tmp_path)

    with db.session() as connection:
        connection.execute(
            """
            INSERT INTO qsos (
                callsign, qso_date, time_on, band, mode, raw_adif
            )
            VALUES ('VK2ABC', '20261201', '1000', '40m', 'SSB', '<EOR>')
            """
        )

        qso_id = connection.execute(
            "SELECT id FROM qsos"
        ).fetchone()["id"]

        activation_cursor = connection.execute(
            """
            INSERT INTO activations (award, reference, start_date)
            VALUES ('WWFF', 'VKFF-1234', '20261201')
            """
        )
        activation_id = activation_cursor.lastrowid

        connection.executemany(
            """
            INSERT INTO award_references (
                qso_id, award, activator_reference, activation_id
            )
            VALUES (?, ?, ?, ?)
            """,
            [
                (qso_id, "WWFF", "VKFF-1234", activation_id),
                (qso_id, "POTA", "VK-1234", None),
                (qso_id, "SOTA", "VK3/XX-001", None),
            ],
        )

    status = get_database_status(db)

    assert status.assigned_activator_references == {
        "WWFF": 1,
        "POTA": 0,
        "SOTA": 0,
    }
    assert status.unassigned_activator_references == {
        "WWFF": 0,
        "POTA": 1,
        "SOTA": 1,
    }


def test_empty_database_has_zero_assignment_counts(tmp_path):
    db = make_database(tmp_path)

    status = get_database_status(db)

    assert status.assigned_activator_references == {
        "WWFF": 0,
        "POTA": 0,
        "SOTA": 0,
    }
    assert status.unassigned_activator_references == {
        "WWFF": 0,
        "POTA": 0,
        "SOTA": 0,
    }
