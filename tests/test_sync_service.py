
import pytest

from wavelog_award_sync.database import Database
from wavelog_award_sync.repository import AwardRepository
from wavelog_award_sync.import_service import ADIFImportService
from wavelog_award_sync.sync_service import SyncService
from wavelog_award_sync.wavelog import WavelogAPIError


SAMPLE_ADIF = """
<CALL:5>VK2IO
<QSO_DATE:8>20261205
<TIME_ON:6>082000
<BAND:3>40m
<MODE:3>SSB
<WWFF_REF:9>VKFF-6670
<EOR>
"""


class FakeWavelogClient:
    def __init__(self, adif=None, error=None):
        self.adif = adif
        self.error = error
        self.calls = []

    def get_contacts_adif(self, fetchfromid=0):
        self.calls.append(fetchfromid)

        if self.error:
            raise self.error

        return self.adif


@pytest.fixture
def sync_setup(tmp_path):
    database = Database(str(tmp_path / "test.db"))
    database.initialize()

    repository = AwardRepository(database)
    import_service = ADIFImportService(repository)

    return database, import_service


def test_sync_imports_contacts(sync_setup):
    database, import_service = sync_setup
    client = FakeWavelogClient(adif=SAMPLE_ADIF)

    service = SyncService(client, import_service)

    result = service.sync()

    assert result.total == 1
    assert result.imported == 1
    assert result.duplicates == 0
    assert result.conflicts == 0
    assert client.calls == [0]



def test_repeated_sync_does_not_duplicate_contacts(sync_setup):
    database, import_service = sync_setup
    client = FakeWavelogClient(adif=SAMPLE_ADIF)

    service = SyncService(client, import_service)

    first_result = service.sync()
    second_result = service.sync()

    assert first_result.imported == 1
    assert second_result.imported == 0
    assert second_result.duplicates == 1



def test_sync_passes_fetchfromid(sync_setup):
    database, import_service = sync_setup
    client = FakeWavelogClient(adif="")

    service = SyncService(client, import_service)

    service.sync(fetchfromid=1234)

    assert client.calls == [1234]



def test_sync_handles_empty_adif(sync_setup):
    database, import_service = sync_setup
    client = FakeWavelogClient(adif="")

    service = SyncService(client, import_service)

    result = service.sync()

    assert result.total == 0
    assert result.imported == 0
    assert result.errors == 0



def test_wavelog_error_prevents_import(sync_setup):
    database, import_service = sync_setup
    client = FakeWavelogClient(
        error=WavelogAPIError("Connection failed")
    )

    service = SyncService(client, import_service)

    with pytest.raises(WavelogAPIError):
        service.sync()

