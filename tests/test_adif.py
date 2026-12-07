
import pytest

from wavelog_award_sync.adif import (
    create_adif_document,
    qso_to_adif,
)
from wavelog_award_sync.models import QSO


def make_qso(fields=None):
    defaults = {
        "call": "VK2IO",
        "qso_date": "2026-12-07 11:33:45",
        "band": "40m",
        "mode": "SSB",
        "freq": "7144000",
        "rst_sent": "54",
        "rst_rcvd": "55",
        "name": "Gerard",
        "qth": "Sydney",
        "gridsquare": "QF56",
        "comment": "Test contact",
    }

    if fields:
        defaults.update(fields)

    return QSO(
        wavelog_id=1234,
        fields=defaults,
    )


def test_qso_to_adif_generates_sota_hunter_record():
    qso = make_qso()

    record = qso_to_adif(
        qso,
        award="SOTA",
        hunter_reference="VK2/CT-001",
    )

    assert "<CALL:5>VK2IO" in record
    assert "<QSO_DATE:8>20261207" in record
    assert "<TIME_ON:6>113345" in record
    assert "<BAND:3>40m" in record
    assert "<MODE:3>SSB" in record
    assert "<FREQ:5>7.144" in record
    assert "<SOTA_REF:10>VK2/CT-001" in record
    assert record.endswith("<EOR>")


def test_qso_to_adif_converts_frequency_to_mhz():
    qso = make_qso({"freq": "28075023"})

    record = qso_to_adif(
        qso,
        award="SOTA",
        hunter_reference="VK2/CT-001",
    )

    assert "<FREQ:9>28.075023" in record


def test_qso_to_adif_includes_optional_fields():
    qso = make_qso()

    record = qso_to_adif(
        qso,
        award="SOTA",
        hunter_reference="VK2/CT-001",
    )

    assert "<RST_SENT:2>54" in record
    assert "<RST_RCVD:2>55" in record
    assert "<NAME:6>Gerard" in record
    assert "<QTH:6>Sydney" in record
    assert "<GRIDSQUARE:4>QF56" in record
    assert "<COMMENT:12>Test contact" in record


def test_qso_to_adif_omits_empty_optional_fields():
    qso = make_qso({
        "rst_sent": "",
        "rst_rcvd": None,
        "name": "",
        "qth": "",
        "gridsquare": "",
        "comment": "",
    })

    record = qso_to_adif(
        qso,
        award="SOTA",
        hunter_reference="VK2/CT-001",
    )

    assert "RST_SENT" not in record
    assert "RST_RCVD" not in record
    assert "NAME" not in record
    assert "QTH" not in record
    assert "GRIDSQUARE" not in record
    assert "COMMENT" not in record


def test_qso_to_adif_rejects_unsupported_award():
    with pytest.raises(ValueError, match="Unsupported award"):
        qso_to_adif(
            make_qso(),
            award="UNKNOWN",
            hunter_reference="TEST",
        )


def test_qso_to_adif_rejects_empty_hunter_reference():
    with pytest.raises(ValueError, match="must not be empty"):
        qso_to_adif(
            make_qso(),
            award="SOTA",
            hunter_reference="",
        )


def test_qso_to_adif_rejects_invalid_frequency():
    qso = make_qso({"freq": "not-a-frequency"})

    with pytest.raises(ValueError, match="Invalid Wavelog frequency"):
        qso_to_adif(
            qso,
            award="SOTA",
            hunter_reference="VK2/CT-001",
        )


def test_qso_to_adif_rejects_invalid_datetime():
    qso = make_qso({"qso_date": "not-a-date"})

    with pytest.raises(ValueError, match="Invalid Wavelog QSO date/time"):
        qso_to_adif(
            qso,
            award="SOTA",
            hunter_reference="VK2/CT-001",
        )


def test_create_adif_document_generates_header_and_records():
    document = create_adif_document([
        "<CALL:5>VK2IO<EOR>",
        "<CALL:5>VK3ABC<EOR>",
    ])

    assert "<ADIF_VER:5>3.1.4" in document
    assert "<PROGRAMID:18>Wavelog Award Sync" in document
    assert "<EOH>" in document
    assert document.count("<EOR>") == 2
