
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


def sample_activator_qso(time="082000"):
    return make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        f"<TIME_ON:{len(time)}>{time}"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<MY_WWFF_REF:9>VKFF-1234"
        "<EOR>"
    )


def test_create_activation(tmp_path):
    repository = make_repository(tmp_path)

    activation_id = repository.create_activation(
        award="WWFF",
        reference="VKFF-1234",
        start_date="20261205",
        station_callsign="VK3DRN",
        notes="Morning activation",
    )

    activation = repository.get_activation(activation_id)

    assert activation["award"] == "WWFF"
    assert activation["reference"] == "VKFF-1234"
    assert activation["start_date"] == "20261205"
    assert activation["end_date"] is None
    assert activation["station_callsign"] == "VK3DRN"
    assert activation["notes"] == "Morning activation"


def test_create_multiple_activations_same_reference_and_date(tmp_path):
    repository = make_repository(tmp_path)

    first_id = repository.create_activation(
        award="WWFF",
        reference="VKFF-1234",
        start_date="20261205",
        notes="Morning",
    )

    second_id = repository.create_activation(
        award="WWFF",
        reference="VKFF-1234",
        start_date="20261205",
        notes="Afternoon",
    )

    assert first_id != second_id

    activations = repository.list_activations("WWFF")

    assert len(activations) == 2
    assert {item["id"] for item in activations} == {
        first_id,
        second_id,
    }


def test_list_activations_can_filter_by_award(tmp_path):
    repository = make_repository(tmp_path)

    wwff_id = repository.create_activation(
        "WWFF", "VKFF-1234", "20261205"
    )
    pota_id = repository.create_activation(
        "POTA", "VK-1234", "20261205"
    )

    wwff_activations = repository.list_activations("WWFF")
    all_activations = repository.list_activations()

    assert [item["id"] for item in wwff_activations] == [wwff_id]
    assert {item["id"] for item in all_activations} == {
        wwff_id,
        pota_id,
    }


def test_get_activation_returns_none_for_unknown_id(tmp_path):
    repository = make_repository(tmp_path)

    assert repository.get_activation(999) is None


def test_assign_qso_to_matching_activation(tmp_path):
    repository = make_repository(tmp_path)
    qso_id = repository.create_qso(sample_activator_qso())

    reference_ids = repository.save_award_references(
        qso_id,
        sample_activator_qso(),
    )

    activation_id = repository.create_activation(
        award="WWFF",
        reference="VKFF-1234",
        start_date="20261205",
    )

    repository.assign_qso_to_activation(
        qso_id,
        "WWFF",
        activation_id,
    )

    with repository.database.session() as connection:
        row = connection.execute(
            """
            SELECT activation_id
            FROM award_references
            WHERE id = ?
            """,
            (reference_ids["WWFF"],),
        ).fetchone()

    assert row["activation_id"] == activation_id


def test_cannot_assign_hunter_only_qso_to_activation(tmp_path):
    repository = make_repository(tmp_path)
    qso_id = repository.create_qso(sample_qso())

    repository.save_award_references(qso_id, sample_qso())

    activation_id = repository.create_activation(
        "WWFF", "VKFF-6670", "20261205"
    )

    with pytest.raises(ValueError):
        repository.assign_qso_to_activation(
            qso_id,
            "WWFF",
            activation_id,
        )


def test_cannot_assign_qso_to_different_activation_reference(tmp_path):
    repository = make_repository(tmp_path)
    qso_id = repository.create_qso(sample_activator_qso())

    repository.save_award_references(
        qso_id,
        sample_activator_qso(),
    )

    activation_id = repository.create_activation(
        "WWFF", "VKFF-9999", "20261205"
    )

    with pytest.raises(ValueError):
        repository.assign_qso_to_activation(
            qso_id,
            "WWFF",
            activation_id,
        )


def test_cannot_assign_qso_to_different_award(tmp_path):
    repository = make_repository(tmp_path)
    qso_id = repository.create_qso(sample_activator_qso())

    repository.save_award_references(
        qso_id,
        sample_activator_qso(),
    )

    activation_id = repository.create_activation(
        "POTA", "VK-1234", "20261205"
    )

    with pytest.raises(ValueError):
        repository.assign_qso_to_activation(
            qso_id,
            "WWFF",
            activation_id,
        )


def sample_pota_activator_qso(time="083000"):
    return make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        f"<TIME_ON:{len(time)}>{time}"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<MY_POTA_REF:7>VK-1234"
        "<EOR>"
    )


def sample_sota_activator_qso(time="084000"):
    return make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        f"<TIME_ON:{len(time)}>{time}"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<MY_SOTA_REF:10>VK3/XX-001"
        "<EOR>"
    )


def test_list_unassigned_activator_references(tmp_path):
    repository = make_repository(tmp_path)

    wwff_qso_id = repository.create_qso(
        sample_activator_qso()
    )
    wwff_refs = repository.save_award_references(
        wwff_qso_id,
        sample_activator_qso(),
    )

    pota_qso_id = repository.create_qso(
        sample_pota_activator_qso()
    )
    repository.save_award_references(
        pota_qso_id,
        sample_pota_activator_qso(),
    )

    activation_id = repository.create_activation(
        "WWFF", "VKFF-1234", "20261205"
    )
    repository.assign_qso_to_activation(
        wwff_qso_id,
        "WWFF",
        activation_id,
    )

    results = repository.list_unassigned_activator_references()

    assert len(results) == 1
    assert results[0]["award"] == "POTA"
    assert results[0]["activator_reference"] == "VK-1234"
    assert results[0]["callsign"] == "VK2IO"
    assert results[0]["qso_date"] == "20261205"
    assert results[0]["time_on"] == "083000"


def test_list_unassigned_activator_references_filters_by_award(
    tmp_path,
):
    repository = make_repository(tmp_path)

    for classified in (
        sample_activator_qso(),
        sample_pota_activator_qso(),
        sample_sota_activator_qso(),
    ):
        qso_id = repository.create_qso(classified)
        repository.save_award_references(qso_id, classified)

    results = repository.list_unassigned_activator_references("SOTA")

    assert len(results) == 1
    assert results[0]["award"] == "SOTA"
    assert results[0]["activator_reference"] == "VK3/XX-001"


def test_list_unassigned_activator_references_excludes_hunter_only(
    tmp_path,
):
    repository = make_repository(tmp_path)

    qso_id = repository.create_qso(sample_qso())
    repository.save_award_references(qso_id, sample_qso())

    results = repository.list_unassigned_activator_references()

    assert results == []


def test_list_unassigned_activator_references_returns_empty_list(
    tmp_path,
):
    repository = make_repository(tmp_path)

    assert repository.list_unassigned_activator_references() == []


def test_list_unassigned_activator_references_rejects_invalid_award(
    tmp_path,
):
    repository = make_repository(tmp_path)

    with pytest.raises(ValueError):
        repository.list_unassigned_activator_references("INVALID")

def test_list_activation_qsos(tmp_path):
    repository = make_repository(tmp_path)
    classified = sample_activator_qso()

    qso_id = repository.create_qso(classified)
    repository.save_award_references(qso_id, classified)

    activation_id = repository.create_activation(
        "WWFF", "VKFF-1234", "20261205"
    )
    repository.assign_qso_to_activation(
        qso_id,
        "WWFF",
        activation_id,
    )

    results = repository.list_activation_qsos(activation_id)

    assert len(results) == 1
    assert results[0]["qso_id"] == qso_id
    assert results[0]["award"] == "WWFF"
    assert results[0]["activator_reference"] == "VKFF-1234"
    assert results[0]["callsign"] == "VK2IO"
    assert results[0]["qso_date"] == "20261205"
    assert results[0]["time_on"] == "082000"
    assert results[0]["band"] == "40m"
    assert results[0]["mode"] == "SSB"


def test_list_activation_qsos_only_returns_requested_activation(
    tmp_path,
):
    repository = make_repository(tmp_path)

    first_qso = sample_activator_qso("082000")
    second_qso = sample_activator_qso("083000")

    first_qso_id = repository.create_qso(first_qso)
    second_qso_id = repository.create_qso(second_qso)

    repository.save_award_references(first_qso_id, first_qso)
    repository.save_award_references(second_qso_id, second_qso)

    first_activation = repository.create_activation(
        "WWFF", "VKFF-1234", "20261205", notes="Morning"
    )
    second_activation = repository.create_activation(
        "WWFF", "VKFF-1234", "20261205", notes="Afternoon"
    )

    repository.assign_qso_to_activation(
        first_qso_id, "WWFF", first_activation
    )
    repository.assign_qso_to_activation(
        second_qso_id, "WWFF", second_activation
    )

    first_results = repository.list_activation_qsos(first_activation)
    second_results = repository.list_activation_qsos(second_activation)

    assert [row["qso_id"] for row in first_results] == [first_qso_id]
    assert [row["qso_id"] for row in second_results] == [second_qso_id]


def test_list_activation_qsos_returns_empty_list(tmp_path):
    repository = make_repository(tmp_path)

    activation_id = repository.create_activation(
        "WWFF", "VKFF-1234", "20261205"
    )

    assert repository.list_activation_qsos(activation_id) == []