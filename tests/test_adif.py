
import pytest

from wavelog_award_sync.adif import parse_adif, parse_fields
from wavelog_award_sync.awards import classify_awards


SAMPLE_ADIF = """\
ADIF_VER:5>3.1.4
<EOH>
<CALL:5>VK2IO<QSO_DATE:8>20261205<TIME_ON:4>0820
<BAND:3>40m<MODE:3>SSB<FREQ:5>7.144
<WWFF_REF:9>VKFF-6670<EOR>
<CALL:5>VK2IO<QSO_DATE:8>20261205<TIME_ON:4>0908
<BAND:3>40m<MODE:3>SSB<FREQ:5>7.144
<WWFF_REF:9>VKFF-1829<EOR>
<CALL:5>VK2IO<QSO_DATE:8>20261205<TIME_ON:4>1009
<BAND:3>20m<MODE:3>SSB<FREQ:6>14.207
<WWFF_REF:9>VKFF-4319<EOR>
<CALL:5>VK2IO<QSO_DATE:8>20261205<TIME_ON:4>1203
<BAND:3>40m<MODE:3>SSB<FREQ:5>7.175
<WWFF_REF:9>VKFF-2902<EOR>
"""


def test_parse_four_sample_qsos():
    qsos = parse_adif(SAMPLE_ADIF)

    assert len(qsos) == 4
    assert all(qso.callsign == "VK2IO" for qso in qsos)


def test_parse_qso_fields():
    qso = parse_adif(SAMPLE_ADIF)[0]

    assert qso.qso_date == "20261205"
    assert qso.time_on == "0820"
    assert qso.band == "40m"
    assert qso.mode == "SSB"
    assert qso.frequency == "7.144"


def test_original_adif_is_preserved():
    qso = parse_adif(SAMPLE_ADIF)[0]

    assert "<WWFF_REF:9>VKFF-6670" in qso.raw_adif


def test_four_hunter_references():
    qsos = parse_adif(SAMPLE_ADIF)

    references = []

    for qso in qsos:
        classified = classify_awards(qso)
        references.append(classified.awards["WWFF"].hunter)

    assert references == [
        "VKFF-6670",
        "VKFF-1829",
        "VKFF-4319",
        "VKFF-2902",
    ]


def test_hunter_and_activator_roles_are_separate():
    adif = (
        "<CALL:5>VK2IO"
        "<WWFF_REF:9>VKFF-6670"
        "<MY_WWFF_REF:9>VKFF-1234"
        "<EOR>"
    )

    qso = parse_adif(adif)[0]
    classified = classify_awards(qso)

    assert classified.awards["WWFF"].hunter == "VKFF-6670"
    assert classified.awards["WWFF"].activator == "VKFF-1234"


def test_multiple_awards_on_one_qso():
    adif = (
        "<CALL:5>VK2IO"
        "<WWFF_REF:9>VKFF-6670"
        "<POTA_REF:6>VK-1234"
        "<SOTA_REF:9>VK3/VC-001"
        "<EOR>"
    )

    qso = parse_adif(adif)[0]
    classified = classify_awards(qso)

    assert set(classified.awards) == {"WWFF", "POTA", "SOTA"}


def test_generic_sig_info_vkff_is_hunter():
    adif = (
        "<CALL:5>VK2IO"
        "<SIG_INFO:9>VKFF-6670"
        "<EOR>"
    )

    qso = parse_adif(adif)[0]
    classified = classify_awards(qso)

    assert classified.awards["WWFF"].hunter == "VKFF-6670"


def test_generic_sig_identifies_pota():
    adif = (
        "<CALL:5>VK2IO"
        "<SIG:4>POTA"
        "<SIG_INFO:7>VK-1234"
        "<EOR>"
    )

    qso = parse_adif(adif)[0]
    classified = classify_awards(qso)

    assert classified.awards["POTA"].hunter == "VK-1234"


def test_unrelated_qso_has_no_award():
    adif = "<CALL:5>VK2IO<QSO_DATE:8>20261205<EOR>"

    qso = parse_adif(adif)[0]
    classified = classify_awards(qso)

    assert classified.awards == {}


def test_incomplete_field_raises_error():
    with pytest.raises(ValueError):
        parse_fields("<CALL:8>VK2IO")

def test_generic_my_sig_identifies_pota_activator():
    adif = (
        "<CALL:5>VK2IO"
        "<MY_SIG:4>POTA"
        "<MY_SIG_INFO:7>VK-1234"
        "<EOR>"
    )

    qso = parse_adif(adif)[0]
    classified = classify_awards(qso)

    assert "POTA" in classified.awards
    assert classified.awards["POTA"].hunter is None
    assert classified.awards["POTA"].activator == "VK-1234"


def test_generic_hunter_and_activator_awards_are_independent():
    adif = (
        "<CALL:5>VK2IO"
        "<SIG:4>POTA"
        "<SIG_INFO:7>VK-1234"
        "<MY_SIG:4>SOTA"
        "<MY_SIG_INFO:10>VK3/VC-001"
        "<EOR>"
    )

    qso = parse_adif(adif)[0]
    classified = classify_awards(qso)

    assert classified.awards["POTA"].hunter == "VK-1234"
    assert classified.awards["POTA"].activator is None

    assert classified.awards["SOTA"].hunter is None
    assert classified.awards["SOTA"].activator == "VK3/VC-001"        


def test_explicit_hunter_reference_takes_precedence():
    adif = (
        "<CALL:5>VK2IO"
        "<WWFF_REF:9>VKFF-6670"
        "<SIG:4>WWFF"
        "<SIG_INFO:9>VKFF-1829"
        "<EOR>"
    )

    qso = parse_adif(adif)[0]
    classified = classify_awards(qso)

    assert classified.awards["WWFF"].hunter == "VKFF-6670"


def test_explicit_activator_reference_takes_precedence():
    adif = (
        "<CALL:5>VK2IO"
        "<MY_WWFF_REF:9>VKFF-1234"
        "<MY_SIG:4>WWFF"
        "<MY_SIG_INFO:9>VKFF-5678"
        "<EOR>"
    )

    qso = parse_adif(adif)[0]
    classified = classify_awards(qso)

    assert classified.awards["WWFF"].activator == "VKFF-1234"


def test_award_without_reference_is_not_classified():
    adif = (
        "<CALL:5>VK2IO"
        "<SIG:4>POTA"
        "<MY_SIG:4>SOTA"
        "<EOR>"
    )

    qso = parse_adif(adif)[0]
    classified = classify_awards(qso)

    assert classified.awards == {}