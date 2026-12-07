
import pytest

from wavelog_award_sync.database import Database
from wavelog_award_sync.repository import AwardRepository


def make_repository(tmp_path):
    database = Database(tmp_path / "repository_test.db")
    database.initialize()
    return AwardRepository(database)


def test_create_submission_batch(tmp_path):
    repository = make_repository(tmp_path)

    batch_id = repository.create_submission_batch(
        award="SOTA",
        destination="Manual ADIF Export",
    )

    batch = repository.get_submission_batch(batch_id)

    assert batch["award"] == "SOTA"
    assert batch["destination"] == "Manual ADIF Export"
    assert batch["status"] == "draft"


def test_add_submission_item(tmp_path):
    repository = make_repository(tmp_path)

    batch_id = repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
    )

    added = repository.add_submission_item(batch_id, 1234)

    assert added is True

    with repository.database.session() as connection:
        row = connection.execute(
            """
            SELECT wavelog_qso_id
            FROM submission_items
            WHERE batch_id = ?
            """,
            (batch_id,),
        ).fetchone()

    assert row["wavelog_qso_id"] == 1234


def test_duplicate_qso_in_same_batch_is_ignored(tmp_path):
    repository = make_repository(tmp_path)

    batch_id = repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
    )

    assert repository.add_submission_item(batch_id, 1234) is True
    assert repository.add_submission_item(batch_id, 1234) is False


def test_same_qso_can_be_added_to_different_batches(tmp_path):
    repository = make_repository(tmp_path)

    first_batch = repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
    )
    second_batch = repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
    )

    assert repository.add_submission_item(first_batch, 1234) is True
    assert repository.add_submission_item(second_batch, 1234) is True


def test_previously_exported_qso_ids(tmp_path):
    repository = make_repository(tmp_path)

    batch_id = repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
        status="exported",
    )

    repository.add_submission_item(batch_id, 1234)
    repository.add_submission_item(batch_id, 5678)

    assert repository.get_previously_exported_qso_ids(
        "SOTA",
        "Manual ADIF Export",
    ) == {1234, 5678}


def test_draft_and_failed_batches_are_not_previously_exported(tmp_path):
    repository = make_repository(tmp_path)

    draft_id = repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
        status="draft",
    )
    failed_id = repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
        status="failed",
    )

    repository.add_submission_item(draft_id, 1234)
    repository.add_submission_item(failed_id, 5678)

    assert repository.get_previously_exported_qso_ids(
        "SOTA",
        "Manual ADIF Export",
    ) == set()


def test_export_history_is_scoped_to_award_and_destination(tmp_path):
    repository = make_repository(tmp_path)

    sota_batch = repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
        status="exported",
    )
    wwff_batch = repository.create_submission_batch(
        "WWFF",
        "Manual ADIF Export",
        status="exported",
    )
    other_destination_batch = repository.create_submission_batch(
        "SOTA",
        "Parks and Peaks",
        status="exported",
    )

    repository.add_submission_item(sota_batch, 100)
    repository.add_submission_item(wwff_batch, 200)
    repository.add_submission_item(other_destination_batch, 300)

    assert repository.get_previously_exported_qso_ids(
        "SOTA",
        "Manual ADIF Export",
    ) == {100}

    assert repository.get_previously_exported_qso_ids(
        "WWFF",
        "Manual ADIF Export",
    ) == {200}

    assert repository.get_previously_exported_qso_ids(
        "SOTA",
        "Parks and Peaks",
    ) == {300}


def test_update_batch_status_to_exported(tmp_path):
    repository = make_repository(tmp_path)

    batch_id = repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
    )

    repository.update_submission_batch_status(
        batch_id,
        "exported",
    )

    batch = repository.get_submission_batch(batch_id)

    assert batch["status"] == "exported"
    assert batch["exported_at"] is not None


def test_update_batch_status_to_submitted(tmp_path):
    repository = make_repository(tmp_path)

    batch_id = repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
    )

    repository.update_submission_batch_status(
        batch_id,
        "submitted",
        external_id="SOTA-123",
    )

    batch = repository.get_submission_batch(batch_id)

    assert batch["status"] == "submitted"
    assert batch["submitted_at"] is not None
    assert batch["external_id"] == "SOTA-123"


def test_update_nonexistent_batch_raises_error(tmp_path):
    repository = make_repository(tmp_path)

    with pytest.raises(ValueError, match="does not exist"):
        repository.update_submission_batch_status(999, "exported")


def test_get_nonexistent_batch_returns_none(tmp_path):
    repository = make_repository(tmp_path)

    assert repository.get_submission_batch(999) is None


def test_list_submission_batches(tmp_path):
    repository = make_repository(tmp_path)

    first = repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
    )
    second = repository.create_submission_batch(
        "WWFF",
        "Manual ADIF Export",
    )

    batches = repository.list_submission_batches()

    assert {batch["id"] for batch in batches} == {first, second}


def test_list_submission_batches_filters_by_award(tmp_path):
    repository = make_repository(tmp_path)

    sota_id = repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
    )
    repository.create_submission_batch(
        "WWFF",
        "Manual ADIF Export",
    )

    batches = repository.list_submission_batches(award="SOTA")

    assert [batch["id"] for batch in batches] == [sota_id]


def test_list_submission_batches_filters_by_destination(tmp_path):
    repository = make_repository(tmp_path)

    manual_id = repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
    )
    repository.create_submission_batch(
        "SOTA",
        "Parks and Peaks",
    )

    batches = repository.list_submission_batches(
        destination="Manual ADIF Export",
    )

    assert [batch["id"] for batch in batches] == [manual_id]


def test_invalid_award_is_rejected(tmp_path):
    repository = make_repository(tmp_path)

    with pytest.raises(ValueError, match="Unsupported award"):
        repository.create_submission_batch(
            "INVALID",
            "Manual ADIF Export",
        )


def test_empty_destination_is_rejected(tmp_path):
    repository = make_repository(tmp_path)

    with pytest.raises(ValueError, match="Destination"):
        repository.create_submission_batch("SOTA", "  ")


def test_invalid_status_is_rejected(tmp_path):
    repository = make_repository(tmp_path)

    with pytest.raises(ValueError, match="Invalid submission status"):
        repository.create_submission_batch(
            "SOTA",
            "Manual ADIF Export",
            status="unknown",
        )


def test_invalid_wavelog_qso_id_is_rejected(tmp_path):
    repository = make_repository(tmp_path)

    batch_id = repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
    )

    for invalid_id in (0, -1, True, "123"):
        with pytest.raises(ValueError, match="Invalid Wavelog QSO ID"):
            repository.add_submission_item(batch_id, invalid_id)


def test_database_contains_no_local_qso_tables(tmp_path):
    repository = make_repository(tmp_path)

    with repository.database.session() as connection:
        tables = {
            row["name"]
            for row in connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                """
            ).fetchall()
        }

    assert "qsos" not in tables
    assert "award_references" not in tables
    assert "qso_sources" not in tables
    assert "submission_batches" in tables
    assert "submission_items" in tables
