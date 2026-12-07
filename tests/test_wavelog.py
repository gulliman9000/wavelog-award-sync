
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
        wavelog_api_key="test-key",
        wavelog_station_id="1",
        database_path="./data/awards.db",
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


def test_client_builds_correct_endpoint(settings):
    client = WavelogClient(settings)

    assert client.endpoint == (
        "https://wavelog.example.com/index.php/api/get_contacts_adif"
    )


def test_get_contacts_adif_sends_correct_request(
    settings,
    monkeypatch,
):
    expected_adif = "<CALL:5>VK2IO<EOR>"
    captured = {}

    def fake_post(url, json, timeout):
        captured["url"] = url
        captured["json"] = json
        captured["timeout"] = timeout

        return FakeResponse({"adif": expected_adif})

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.post",
        fake_post,
    )

    client = WavelogClient(settings)
    result = client.get_contacts_adif()

    assert result == expected_adif
    assert captured["url"] == client.endpoint
    assert captured["json"] == {
        "key": "test-key",
        "station_id": "1",
        "fetchfromid": 0,
    }
    assert captured["timeout"] == 30


def test_fetchfromid_can_be_specified(settings, monkeypatch):
    captured = {}

    def fake_post(url, json, timeout):
        captured.update(json)
        return FakeResponse({"adif": ""})

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.post",
        fake_post,
    )

    client = WavelogClient(settings)
    client.get_contacts_adif(fetchfromid=1234)

    assert captured["fetchfromid"] == 1234


@pytest.mark.parametrize("value", [-1, 1.5, "123", True])
def test_invalid_fetchfromid_is_rejected(settings, value):
    client = WavelogClient(settings)

    with pytest.raises(ValueError):
        client.get_contacts_adif(fetchfromid=value)


def test_http_error_is_reported(settings, monkeypatch):
    def fake_post(url, json, timeout):
        return FakeResponse(status_code=500)

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.post",
        fake_post,
    )

    client = WavelogClient(settings)

    with pytest.raises(WavelogAPIError, match="Unable to retrieve"):
        client.get_contacts_adif()


def test_connection_error_is_reported(settings, monkeypatch):
    def fake_post(url, json, timeout):
        raise requests.exceptions.ConnectionError("Connection failed")

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.post",
        fake_post,
    )

    client = WavelogClient(settings)

    with pytest.raises(WavelogAPIError):
        client.get_contacts_adif()


def test_invalid_json_is_reported(settings, monkeypatch):
    def fake_post(url, json, timeout):
        return FakeResponse(json_error=True)

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.post",
        fake_post,
    )

    client = WavelogClient(settings)

    with pytest.raises(WavelogAPIError, match="invalid JSON"):
        client.get_contacts_adif()


def test_missing_adif_field_is_reported(settings, monkeypatch):
    def fake_post(url, json, timeout):
        return FakeResponse({"message": "No contacts"})

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.post",
        fake_post,
    )

    client = WavelogClient(settings)

    with pytest.raises(WavelogAPIError, match="does not contain"):
        client.get_contacts_adif()


def test_non_string_adif_is_rejected(settings, monkeypatch):
    def fake_post(url, json, timeout):
        return FakeResponse({"adif": None})

    monkeypatch.setattr(
        "wavelog_award_sync.wavelog.requests.post",
        fake_post,
    )

    client = WavelogClient(settings)

    with pytest.raises(WavelogAPIError, match="invalid ADIF"):
        client.get_contacts_adif()
