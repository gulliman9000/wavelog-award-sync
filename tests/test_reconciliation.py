
from wavelog_award_sync.adif import parse_adif
from wavelog_award_sync.awards import classify_awards
from wavelog_award_sync.reconciliation import (
    normalise_time,
    qso_identity,
    reconcile_qsos,
)


def make_classified(adif: str):
    qso = parse_adif(adif)[0]
    return classify_awards(qso)


def test_time_normalisation():
    assert normalise_time("082000") == "0820"
    assert normalise_time("0820") == "0820"


def test_invalid_time_is_rejected():
    import pytest

    with pytest.raises(ValueError):
        normalise_time("256000")


def test_same_qso_with_different_time_precision():
    wavelog = make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        "<TIME_ON:6>082000"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<WWFF_REF:9>VKFF-6670"
        "<EOR>"
    )

    ota = make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        "<TIME_ON:4>0820"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<SIG:4>WWFF"
        "<SIG_INFO:9>VKFF-6670"
        "<EOR>"
    )

    result = reconcile_qsos(wavelog, ota)

    assert result.status == "duplicate"
    assert result.merged is not None


def test_different_park_references_are_a_conflict():
    first = make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        "<TIME_ON:4>0820"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<WWFF_REF:9>VKFF-6670"
        "<EOR>"
    )

    second = make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        "<TIME_ON:4>0820"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<WWFF_REF:9>VKFF-1829"
        "<EOR>"
    )

    result = reconcile_qsos(first, second)

    assert result.status == "conflict"
    assert result.conflicts


def test_different_times_are_separate_contacts():
    first = make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        "<TIME_ON:4>0820"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<WWFF_REF:9>VKFF-6670"
        "<EOR>"
    )

    second = make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        "<TIME_ON:4>0908"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<WWFF_REF:9>VKFF-1829"
        "<EOR>"
    )

    result = reconcile_qsos(first, second)

    assert result.status == "different"


def test_missing_reference_can_be_filled():
    first = make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        "<TIME_ON:4>0820"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<EOR>"
    )

    second = make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        "<TIME_ON:4>0820"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<WWFF_REF:9>VKFF-6670"
        "<EOR>"
    )

    result = reconcile_qsos(first, second)

    assert result.status == "duplicate"
    assert result.merged is not None
    assert result.merged.awards["WWFF"].hunter == "VKFF-6670"


def test_hunter_and_activator_references_are_reconciled_separately():
    first = make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        "<TIME_ON:4>0820"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<WWFF_REF:9>VKFF-6670"
        "<EOR>"
    )

    second = make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        "<TIME_ON:4>0820"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<MY_WWFF_REF:9>VKFF-1234"
        "<EOR>"
    )

    result = reconcile_qsos(first, second)

    assert result.status == "duplicate"
    assert result.merged is not None
    assert result.merged.awards["WWFF"].hunter == "VKFF-6670"
    assert result.merged.awards["WWFF"].activator == "VKFF-1234"


def test_different_seconds_are_separate_contacts():
    first = make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        "<TIME_ON:6>082015"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<WWFF_REF:9>VKFF-6670"
        "<EOR>"
    )

    second = make_classified(
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        "<TIME_ON:6>082045"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<WWFF_REF:9>VKFF-1829"
        "<EOR>"
    )

    result = reconcile_qsos(first, second)

    assert result.status == "different"