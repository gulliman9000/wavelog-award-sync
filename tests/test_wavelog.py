
import requests
import pytest

from wavelog_award_sync.config import Settings
from wavelog_award_sync.wavelog import (
    WavelogAPIError,
    WavelogClient,
)


@pytest.fixture
def settings():
    return Settings(
        wavelog_url="https://wavelog.example.com",
        wavelog_api_v2_token="test-key",
        wavelog_station_id="1",
        database_path="./data/awards_v2.db",
    )


class FakeResponse:
    def __init__(self, data=None, status_code=200, json_error=False):
        self.data = data
        self.status_code = status_code
        self.json_error = json_error

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(
                f"HTTP {self.status_code}"
            )

    def json(self):
        if self.json_error:
            raise ValueError("Invalid JSON")

        return self.data


def make_response(
    contacts=None,
    has_more=False,
):
    return {
        "data": contacts if contacts is not None else [],
        "meta": {
            "has_more": has_more,
        },
    }


SAMPLE_QSO = {
    "id": 1234,
    "station_id": 1,
    "call": "VK2IO",
    "qso_date": "2026-12-05 08:20:00",
    "band": "40m",
    "mode": "SSB",
    "freq": "7144000",
    "wwff_ref": "VKFF-6670",
    "pota_ref": "",
    "sota_ref": "",
}


def test_client_builds_correct_endpoint(settings):
    client = WavelogClient(settings)

    assert client.endpoint == (
        "https://wavelog.example.com/index.php/api/v2/qso"
    )


def test_client_builds_bearer_headers(settings):
    client = WavelogClient(settings)

    assert client.headers == {
        "Authorization": "Bearer test-key",
        "Accept": "application/json",
    }


def test_get_contacts_sends_correct_request(
    settings,
    monkeypatch,
):
    captured = {}

    def fake_get(url, headers, params, timeout):
        captured["url"] = url
        captured["headers"] = headers
        captured["params"] = params
        captured["timeout"] = timeout

        return FakeResponse(
            make_response([SAMPLE_QSO])
        )

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.get",
        fake_get,
    )

    client = WavelogClient(settings)
    result = client.get_contacts()

    assert result == [SAMPLE_QSO]
    assert captured["url"] == client.endpoint
    assert captured["headers"] == {
        "Authorization": "Bearer test-key",
        "Accept": "application/json",
    }
    assert captured["params"] == {
        "station_id": "1",
        "page": 1,
        "per_page": 5000,
    }
    assert captured["timeout"] == 30


def test_get_contacts_preserves_wavelog_qso_id(
    settings,
    monkeypatch,
):
    def fake_get(url, headers, params, timeout):
        return FakeResponse(
            make_response([SAMPLE_QSO])
        )

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.get",
        fake_get,
    )

    client = WavelogClient(settings)
    result = client.get_contacts()

    assert result[0]["id"] == 1234


def test_get_contacts_uses_pagination(
    settings,
    monkeypatch,
):
    second_qso = {
        **SAMPLE_QSO,
        "id": 1233,
        "call": "VK3ABC",
    }

    captured_params = []

    responses = [
        make_response([SAMPLE_QSO], has_more=True),
        make_response([second_qso], has_more=False),
    ]

    def fake_get(url, headers, params, timeout):
        captured_params.append(params.copy())
        return FakeResponse(responses.pop(0))

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.get",
        fake_get,
    )

    client = WavelogClient(settings)
    result = client.get_contacts()

    assert result == [SAMPLE_QSO, second_qso]
    assert len(captured_params) == 2
    assert captured_params[0]["page"] == 1
    assert captured_params[1]["page"] == 2
    assert captured_params[0]["per_page"] == 5000
    assert captured_params[1]["per_page"] == 5000


def test_empty_response_returns_empty_list(settings, monkeypatch):
    def fake_get(url, headers, params, timeout):
        return FakeResponse(make_response())

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.get",
        fake_get,
    )

    client = WavelogClient(settings)

    assert client.get_contacts() == []


def test_http_error_is_reported(settings, monkeypatch):
    def fake_get(url, headers, params, timeout):
        return FakeResponse(status_code=500)

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.get",
        fake_get,
    )

    client = WavelogClient(settings)

    with pytest.raises(WavelogAPIError, match="Unable to retrieve"):
        client.get_contacts()


def test_connection_error_is_reported(settings, monkeypatch):
    def fake_get(url, headers, params, timeout):
        raise requests.exceptions.ConnectionError(
            "Connection failed"
        )

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.get",
        fake_get,
    )

    client = WavelogClient(settings)

    with pytest.raises(WavelogAPIError):
        client.get_contacts()


def test_invalid_json_is_reported(settings, monkeypatch):
    def fake_get(url, headers, params, timeout):
        return FakeResponse(json_error=True)

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.get",
        fake_get,
    )

    client = WavelogClient(settings)

    with pytest.raises(WavelogAPIError, match="invalid JSON"):
        client.get_contacts()


def test_missing_data_is_reported(settings, monkeypatch):
    def fake_get(url, headers, params, timeout):
        return FakeResponse({"message": "No contacts"})

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.get",
        fake_get,
    )

    client = WavelogClient(settings)

    with pytest.raises(WavelogAPIError, match="missing contact data"):
        client.get_contacts()


def test_invalid_data_type_is_rejected(settings, monkeypatch):
    def fake_get(url, headers, params, timeout):
        return FakeResponse(
            {
                "data": {},
                "meta": {"has_more": False},
            }
        )

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.get",
        fake_get,
    )

    client = WavelogClient(settings)

    with pytest.raises(WavelogAPIError, match="missing contact data"):
        client.get_contacts()


def test_invalid_pagination_metadata_is_rejected(
    settings,
    monkeypatch,
):
    def fake_get(url, headers, params, timeout):
        return FakeResponse(
            {
                "data": [],
                "meta": {"has_more": "false"},
            }
        )

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.get",
        fake_get,
    )

    client = WavelogClient(settings)

    with pytest.raises(WavelogAPIError, match="pagination"):
        client.get_contacts()


@pytest.mark.parametrize(
    "qso_id",
    [None, 0, -1, "1234", 1.5, True],
)
def test_invalid_qso_id_is_rejected(
    settings,
    monkeypatch,
    qso_id,
):
    invalid_qso = {
        **SAMPLE_QSO,
        "id": qso_id,
    }

    def fake_get(url, headers, params, timeout):
        return FakeResponse(
            make_response([invalid_qso])
        )

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.get",
        fake_get,
    )

    client = WavelogClient(settings)

    with pytest.raises(WavelogAPIError, match="invalid ID"):
        client.get_contacts()


def test_non_dictionary_qso_is_rejected(settings, monkeypatch):
    def fake_get(url, headers, params, timeout):
        return FakeResponse(
            make_response(["invalid QSO"])
        )

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.get",
        fake_get,
    )

    client = WavelogClient(settings)

    with pytest.raises(WavelogAPIError, match="invalid QSO record"):
        client.get_contacts()


def test_duplicate_qso_id_across_pages_is_rejected(
    settings,
    monkeypatch,
):
    responses = [
        make_response([SAMPLE_QSO], has_more=True),
        make_response([SAMPLE_QSO], has_more=False),
    ]

    def fake_get(url, headers, params, timeout):
        return FakeResponse(responses.pop(0))

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.get",
        fake_get,
    )

    client = WavelogClient(settings)

    with pytest.raises(WavelogAPIError, match="duplicate QSO ID"):
        client.get_contacts()


def test_empty_page_with_more_results_is_rejected(
    settings,
    monkeypatch,
):
    def fake_get(url, headers, params, timeout):
        return FakeResponse(
            make_response([], has_more=True)
        )

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.get",
        fake_get,
    )

    client = WavelogClient(settings)

    with pytest.raises(WavelogAPIError, match="no QSOs"):
        client.get_contacts()
