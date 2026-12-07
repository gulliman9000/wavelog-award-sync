
import pytest

from wavelog_award_sync.adif import parse_adif
from wavelog_award_sync.awards import classify_awards
from wavelog_award_sync.database import Database
from wavelog_award_sync.repository import (
    AwardReferenceConflict,
    AwardRepository,
)


def make_classified(adif):
    return classify_awards(parse_adif(adif)[0])


def make_repository(tmp_path):
    database = Database(tmp_path / "repository_test.db")
    database.initialize()
    return AwardRepository(database)


def sample_qso(time="082000", reference="VKFF-6670"):
    return make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        f"<TIME_ON:{len(time)}>{time}"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        f"<WWFF_REF:9>{reference}"
        "<EOR>"
    )


def test_create_qso(tmp_path):
    repository = make_repository(tmp_path)
    classified = sample_qso()

    qso_id = repository.create_qso(classified)

    with repository.database.session() as connection:
        row = connection.execute(
            "SELECT * FROM qsos WHERE id = ?",
            (qso_id,),
        ).fetchone()

    assert row["callsign"] == "VK2IO"
    assert row["qso_date"] == "20261205"
    assert row["time_on"] == "082000"
    assert row["band"] == "40m"
    assert row["mode"] == "SSB"
    assert row["raw_adif"] == classified.qso.raw_adif


def test_find_qso_candidates_by_minute(tmp_path):
    repository = make_repository(tmp_path)

    first_id = repository.create_qso(sample_qso("082000"))
    second_id = repository.create_qso(
        sample_qso("082045", "VKFF-1829")
    )

    candidates = repository.find_qso_candidates(sample_qso("0820"))

    assert {row["id"] for row in candidates} == {first_id, second_id}


def test_record_source_prevents_duplicate_source_record(tmp_path):
    repository = make_repository(tmp_path)
    qso_id = repository.create_qso(sample_qso())

    first = repository.record_source(
        qso_id, "Wavelog", "record-123"
    )
    second = repository.record_source(
        qso_id, "Wavelog", "record-123"
    )

    assert first is True
    assert second is False


def test_award_references_can_be_filled_from_another_source(tmp_path):
    repository = make_repository(tmp_path)
    qso_id = repository.create_qso(sample_qso())

    hunter = sample_qso()
    reference_ids = repository.save_award_references(qso_id, hunter)

    activator_only = make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        "<TIME_ON:6>082000"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<MY_WWFF_REF:9>VKFF-1234"
        "<EOR>"
    )

    updated_ids = repository.save_award_references(
        qso_id, activator_only
    )

    assert updated_ids["WWFF"] == reference_ids["WWFF"]

    with repository.database.session() as connection:
        row = connection.execute(
            """
            SELECT hunter_reference, activator_reference
            FROM award_references
            WHERE qso_id = ? AND award = 'WWFF'
            """,
            (qso_id,),
        ).fetchone()

    assert row["hunter_reference"] == "VKFF-6670"
    assert row["activator_reference"] == "VKFF-1234"


def test_conflicting_award_reference_is_not_overwritten(tmp_path):
    repository = make_repository(tmp_path)
    qso_id = repository.create_qso(sample_qso())

    repository.save_award_references(qso_id, sample_qso())

    conflicting = sample_qso(reference="VKFF-1829")

    with pytest.raises(AwardReferenceConflict):
        repository.save_award_references(qso_id, conflicting)

    with repository.database.session() as connection:
        row = connection.execute(
            """
            SELECT hunter_reference
            FROM award_references
            WHERE qso_id = ? AND award = 'WWFF'
            """,
            (qso_id,),
        ).fetchone()

    assert row["hunter_reference"] == "VKFF-6670"


def test_submission_batch_and_item(tmp_path):
    repository = make_repository(tmp_path)
    qso_id = repository.create_qso(sample_qso())

    reference_ids = repository.save_award_references(
        qso_id, sample_qso()
    )

    batch_id = repository.create_submission_batch(
        award="WWFF",
        destination="On The Air",
        status="exported",
    )

    repository.add_submission_item(
        batch_id,
        reference_ids["WWFF"],
    )

    with repository.database.session() as connection:
        row = connection.execute(
            """
            SELECT b.status, b.destination, si.award_reference_id
            FROM submission_batches b
            JOIN submission_items si ON si.batch_id = b.id
            WHERE b.id = ?
            """,
            (batch_id,),
        ).fetchone()

    assert row["status"] == "exported"
    assert row["destination"] == "On The Air"
    assert row["award_reference_id"] == reference_ids["WWFF"]
