
import requests

from .config import Settings


class WavelogAPIError(Exception):
    """Raised when the Wavelog API request fails."""


class WavelogClient:
    """Read-only client for retrieving contacts from Wavelog."""

    def __init__(
        self,
        settings: Settings,
        timeout: int = 30,
    ):
        self.settings = settings
        self.timeout = timeout

        self.endpoint = (
            f"{settings.wavelog_url}/index.php/api/get_contacts_adif"
        )

    def get_contacts_adif(
        self,
        fetchfromid: int = 0,
    ) -> str:
        """Retrieve contacts from Wavelog as an ADIF document."""

        if (
            not isinstance(fetchfromid, int)
            or isinstance(fetchfromid, bool)
            or fetchfromid < 0
        ):
            raise ValueError(
                "fetchfromid must be a non-negative integer."
            )

        payload = {
            "key": self.settings.wavelog_api_key,
            "station_id": self.settings.wavelog_station_id,
            "fetchfromid": fetchfromid,
        }

        try:
            response = requests.post(
                self.endpoint,
                json=payload,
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

        if "adif" not in result:
            raise WavelogAPIError(
                "Wavelog response does not contain an ADIF field."
            )

        adif = result["adif"]

        if not isinstance(adif, str):
            raise WavelogAPIError(
                "Wavelog returned an invalid ADIF value."
            )

        return adif
