
import requests

from .config import Settings


class WavelogAPIError(Exception):
    """Raised when the Wavelog API request fails."""


class WavelogClient:
    """Read-only client for retrieving contacts from Wavelog API v2."""

    def __init__(
        self,
        settings: Settings,
        timeout: int = 30,
    ):
        self.settings = settings
        self.timeout = timeout

        self.endpoint = (
            f"{settings.wavelog_url}/index.php/api/v2/qso"
        )

        self.headers = {
            "Authorization": (
                f"Bearer {settings.wavelog_api_v2_token}"
            ),
            "Accept": "application/json",
        }

    def get_contacts(self) -> list[dict]:
        """Retrieve all contacts from Wavelog as JSON records."""

        page = 1
        contacts = []
        seen_ids = set()

        while True:
            params = {
                "station_id": self.settings.wavelog_station_id,
                "page": page,
                "per_page": 5000,
            }

            try:
                response = requests.get(
                    self.endpoint,
                    headers=self.headers,
                    params=params,
                    timeout=self.timeout,
                )

                response.raise_for_status()

            except requests.exceptions.RequestException as exc:
                raise WavelogAPIError(
                    "Unable to retrieve contacts from Wavelog."
                ) from exc

            try:
                result = response.json()
            except ValueError as exc:
                raise WavelogAPIError(
                    "Wavelog returned an invalid JSON response."
                ) from exc

            if not isinstance(result, dict):
                raise WavelogAPIError(
                    "Wavelog returned an unexpected response format."
                )

            data = result.get("data")
            meta = result.get("meta")

            if not isinstance(data, list) or not isinstance(meta, dict):
                raise WavelogAPIError(
                    "Wavelog response is missing contact data or metadata."
                )

            has_more = meta.get("has_more")

            if not isinstance(has_more, bool):
                raise WavelogAPIError(
                    "Wavelog returned invalid pagination metadata."
                )

            for contact in data:
                if not isinstance(contact, dict):
                    raise WavelogAPIError(
                        "Wavelog returned an invalid QSO record."
                    )

                qso_id = contact.get("id")

                if (
                    not isinstance(qso_id, int)
                    or isinstance(qso_id, bool)
                    or qso_id <= 0
                ):
                    raise WavelogAPIError(
                        "Wavelog returned a QSO with an invalid ID."
                    )

                if qso_id in seen_ids:
                    raise WavelogAPIError(
                        "Wavelog returned a duplicate QSO ID."
                    )

                seen_ids.add(qso_id)
                contacts.append(contact)

            if not has_more:
                break

            if not data:
                raise WavelogAPIError(
                    "Wavelog indicated more pages but returned no QSOs."
                )

            page += 1

        return contacts
