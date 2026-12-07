
from wavelog_award_sync.database import Database
from wavelog_award_sync.import_service import ADIFImportService
from wavelog_award_sync.repository import AwardRepository


def make_service(tmp_path):
    database = Database(tmp_path / "service_test.db")
    database.initialize()

    repository = AwardRepository(database)
    return ADIFImportService(repository), database


def sample_record(time="082000", reference="VKFF-6670"):
    return (
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        f"<TIME_ON:{len(time)}>{time}"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        f"<WWFF_REF:{len(reference)}>{reference}"
        "<EOR>"
    )


def test_import_document_imports_multiple_qsos(tmp_path):
    service, database = make_service(tmp_path)

    adif = (
        sample_record("082000")
        + sample_record("083000", "VKFF-1829")
    )

    summary = service.import_document(adif)

    assert summary.total == 2
    assert summary.imported == 2
    assert summary.duplicates == 0
    assert summary.conflicts == 0
    assert summary.errors == 0

    with database.session() as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM qsos"
        ).fetchone()[0]

    assert count == 2


def test_reimport_document_detects_duplicates(tmp_path):
    service, database = make_service(tmp_path)

    adif = sample_record()

    first = service.import_document(adif)
    second = service.import_document(adif)

    assert first.imported == 1
    assert second.duplicates == 1
    assert second.imported == 0

    with database.session() as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM qsos"
        ).fetchone()[0]

    assert count == 1


def test_import_document_reports_conflicts_and_continues(tmp_path):
    service, database = make_service(tmp_path)

    # Establish an existing QSO.
    service.import_document(sample_record())

    # First record conflicts with the existing reference.
    # Second record is a new contact and should still import.
    adif = (
        sample_record(reference="VKFF-1829")
        + sample_record("083000", "VKFF-1234")
    )

    summary = service.import_document(adif)

    assert summary.total == 2
    assert summary.conflicts == 1
    assert summary.imported == 1
    assert summary.errors == 0
    assert len(summary.conflict_details) == 1

    with database.session() as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM qsos"
        ).fetchone()[0]

    assert count == 2


def test_invalid_adif_is_reported(tmp_path):
    service, database = make_service(tmp_path)

    summary = service.import_document(
        "<CALL:10>VK2IO<EOR>"
    )

    assert summary.errors == 1
    assert summary.total == 0
    assert len(summary.error_details) == 1

    with database.session() as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM qsos"
        ).fetchone()[0]

    assert count == 0
