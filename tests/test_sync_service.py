
from datetime import date

import pytest

from wavelog_award_sync.models import ClassifiedQSO
from wavelog_award_sync.sync_service import SyncService
from wavelog_award_sync.wavelog import WavelogAPIError


class FakeWavelogClient:
    def __init__(self, contacts=None, error=None):
        self.contacts = contacts or []
        self.error = error
        self.calls = 0

    def get_contacts(self):
        self.calls += 1

        if self.error:
            raise self.error

        return self.contacts


@pytest.fixture
def sample_contacts():
    return [
        {
            "id": 1001,
            "call": "VK2IO",
            "qso_date": "2026-12-05 08:20:00",
            "band": "40m",
            "mode": "SSB",
            "freq": "7144000",
            "wwff_ref": "VKFF-6670",
        },
        {
            "id": 1002,
            "call": "VK3ABC",
            "qso_date": "2026-12-06 09:30:00",
            "band": "20m",
            "mode": "FT8",
            "freq": "14074000",
            "sota_ref": "VK3/VC-001",
        },
        {
            "id": 1003,
            "call": "VK4XYZ",
            "qso_date": "2026-12-07 10:15:00",
            "band": "40m",
            "mode": "SSB",
            "freq": "7144000",
            "pota_ref": "VK-1234",
        },
        {
            "id": 1004,
            "call": "VK5DEF",
            "qso_date": "2026-11-30 12:00:00",
            "band": "40m",
            "mode": "SSB",
            "freq": "7144000",
            "wwff_ref": "VKFF-1234",
        },
    ]


def test_sync_returns_classified_qsos(sample_contacts):
    client = FakeWavelogClient(contacts=sample_contacts)
    service = SyncService(client)

    result = service.sync(
        start_date=date(2026, 12, 5),
        end_date=date(2026, 12, 7),
    )

    assert len(result) == 3
    assert all(isinstance(qso, ClassifiedQSO) for qso in result)

    assert result[0].qso.wavelog_id == 1001
    assert result[0].awards["WWFF"].hunter == "VKFF-6670"

    assert result[1].qso.wavelog_id == 1002
    assert result[1].awards["SOTA"].hunter == "VK3/VC-001"

    assert result[2].qso.wavelog_id == 1003
    assert result[2].awards["POTA"].hunter == "VK-1234"

    assert client.calls == 1


def test_sync_filters_contacts_by_date_range(sample_contacts):
    client = FakeWavelogClient(contacts=sample_contacts)
    service = SyncService(client)

    result = service.sync(
        start_date=date(2026, 12, 6),
        end_date=date(2026, 12, 6),
    )

    assert len(result) == 1
    assert result[0].qso.wavelog_id == 1002


def test_sync_supports_start_date_only(sample_contacts):
    client = FakeWavelogClient(contacts=sample_contacts)
    service = SyncService(client)

    result = service.sync(
        start_date=date(2026, 12, 6),
    )

    assert [qso.qso.wavelog_id for qso in result] == [
        1002,
        1003,
    ]


def test_sync_supports_end_date_only(sample_contacts):
    client = FakeWavelogClient(contacts=sample_contacts)
    service = SyncService(client)

    result = service.sync(
        end_date=date(2026, 12, 5),
    )

    assert [qso.qso.wavelog_id for qso in result] == [
        1001,
        1004,
    ]


def test_sync_returns_empty_list_when_no_contacts_match():
    client = FakeWavelogClient(contacts=[])
    service = SyncService(client)

    result = service.sync(
        start_date=date(2026, 12, 5),
        end_date=date(2026, 12, 7),
    )

    assert result == []


def test_sync_ignores_invalid_qso_dates():
    client = FakeWavelogClient(
        contacts=[
            {
                "id": 1001,
                "call": "VK2IO",
                "qso_date": "invalid-date",
                "wwff_ref": "VKFF-6670",
            }
        ]
    )
    service = SyncService(client)

    result = service.sync(
        start_date=date(2026, 12, 5),
        end_date=date(2026, 12, 7),
    )

    assert result == []


def test_sync_rejects_days_less_than_one():
    client = FakeWavelogClient()
    service = SyncService(client)

    with pytest.raises(ValueError, match="days must be at least 1"):
        service.sync(days=0)


def test_sync_rejects_reversed_date_range():
    client = FakeWavelogClient()
    service = SyncService(client)

    with pytest.raises(
        ValueError,
        match="start_date must not be after end_date",
    ):
        service.sync(
            start_date=date(2026, 12, 7),
            end_date=date(2026, 12, 5),
        )


def test_wavelog_error_is_propagated():
    client = FakeWavelogClient(
        error=WavelogAPIError("Connection failed")
    )
    service = SyncService(client)

    with pytest.raises(WavelogAPIError):
        service.sync()

    assert client.calls == 1
