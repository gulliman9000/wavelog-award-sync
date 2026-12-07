
from wavelog_award_sync.database import Database
from wavelog_award_sync.repository import AwardRepository


def make_repository(tmp_path):
    database = Database(tmp_path / "test_status.db")
    database.initialize()
    return AwardRepository(database)


def test_empty_submission_status(tmp_path):
    repository = make_repository(tmp_path)

    batches = repository.list_submission_batches()

    assert batches == []


def test_status_lists_submission_batches(tmp_path):
    repository = make_repository(tmp_path)

    repository.create_submission_batch(
        award="SOTA",
        destination="Manual ADIF Export",
        status="draft",
    )
    repository.create_submission_batch(
        award="WWFF",
        destination="WWFF",
        status="exported",
    )

    batches = repository.list_submission_batches()

    assert len(batches) == 2
    assert {batch["award"] for batch in batches} == {
        "SOTA",
        "WWFF",
    }


def test_status_filters_by_award(tmp_path):
    repository = make_repository(tmp_path)

    repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
    )
    repository.create_submission_batch(
        "WWFF",
        "WWFF",
    )

    batches = repository.list_submission_batches(award="SOTA")

    assert len(batches) == 1
    assert batches[0]["award"] == "SOTA"


def test_status_filters_by_destination(tmp_path):
    repository = make_repository(tmp_path)

    repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
    )
    repository.create_submission_batch(
        "SOTA",
        "Parks and Peaks",
    )

    batches = repository.list_submission_batches(
        destination="Parks and Peaks",
    )

    assert len(batches) == 1
    assert batches[0]["destination"] == "Parks and Peaks"


def test_status_displays_batch_status_changes(tmp_path):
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
    assert batch["submitted_at"] is None


def test_status_does_not_modify_database(tmp_path):
    repository = make_repository(tmp_path)

    batch_id = repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
    )
    repository.add_submission_item(batch_id, 1234)

    before = repository.get_submission_batch(batch_id)
    before_items = repository.get_previously_exported_qso_ids(
        "SOTA",
        "Manual ADIF Export",
    )

    repository.list_submission_batches()

    after = repository.get_submission_batch(batch_id)
    after_items = repository.get_previously_exported_qso_ids(
        "SOTA",
        "Manual ADIF Export",
    )

    assert after["status"] == before["status"]
    assert after["created_at"] == before["created_at"]
    assert after_items == before_items == set()


def test_status_includes_submission_batch_items(tmp_path):
    repository = make_repository(tmp_path)

    batch_id = repository.create_submission_batch(
        "SOTA",
        "Manual ADIF Export",
    )

    assert repository.add_submission_item(batch_id, 1234)
    assert repository.add_submission_item(batch_id, 5678)

    exported_ids = repository.get_previously_exported_qso_ids(
        "SOTA",
        "Manual ADIF Export",
    )

    assert exported_ids == set()

    repository.update_submission_batch_status(batch_id, "exported")

    exported_ids = repository.get_previously_exported_qso_ids(
        "SOTA",
        "Manual ADIF Export",
    )

    assert exported_ids == {1234, 5678}
