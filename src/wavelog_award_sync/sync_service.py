
from .import_service import ADIFImportService, ADIFImportSummary
from .wavelog import WavelogClient


class SyncService:
    """Synchronise contacts from Wavelog into the award database."""

    def __init__(
        self,
        wavelog_client: WavelogClient,
        import_service: ADIFImportService,
    ):
        self.wavelog_client = wavelog_client
        self.import_service = import_service

    def sync(
        self,
        fetchfromid: int = 0,
    ) -> ADIFImportSummary:
        """
        Retrieve contacts from Wavelog and import them.

        By default, fetch the full Wavelog log. The local database
        is responsible for preventing duplicate imports.
        """

        adif = self.wavelog_client.get_contacts_adif(
            fetchfromid=fetchfromid,
        )

        return self.import_service.import_document(
            adif,
            source="WAVELOG",
        )
