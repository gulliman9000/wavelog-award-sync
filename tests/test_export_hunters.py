
import pytest

from wavelog_award_sync.database import Database
from wavelog_award_sync.models import (
    QSO,
    AwardReferences,
    ClassifiedQSO,
)
from wavelog_award_sync.repository import AwardRepository
from wavelog_award_sync.export_hunters import (
    HunterExportError,
    HunterExportService,
)


def make_repository(tmp_path):
    database = Database(tmp_path / "hunter_export_test.db")
    database.initialize()
    return AwardRepository(database)


def make_classified_qso(
    qso_id=1234,
    award="SOTA",
    reference="VK3/VC-001",
    time="08:20:00",
):
    qso = QSO(
        wavelog_id=qso_id,
        fields={
            "call": "VK2IO",
            "qso_date": f"2026-12-05 {time}",
            "band": "40m",
            "mode": "SSB",
            "freq": "7144000",
            "rst_sent": "54",
            "rst_rcvd": "55",
        },
    )

    return ClassifiedQSO(
        qso=qso,
        awards={
            award: AwardReferences(hunter=reference),
        },
    )


def test_export_sota_hunters_creates_adif_file(tmp_path):
    repository = make_repository(tmp_path)
    qsos = [make_classified_qso()]

    output_path = tmp_path / "sota_hunters.adi"
    service = HunterExportService(repository)

    result = service.export_hunters(
        qsos,
        "SOTA",
        output_path,
    )

    assert output_path.exists()
    assert result.qso_count == 1
    assert result.file_path == output_path
    assert result.batch_id is not None

    exported = output_path.read_text(encoding="utf-8")

    assert "<ADIF_VER:5>3.1.4" in exported
    assert "<CALL:5>VK2IO" in exported
    assert "<SOTA_REF:10>VK3/VC-001" in exported
    assert exported.count("<EOR>") == 1


def test_export_creates_exported_submission_batch(tmp_path):
    repository = make_repository(tmp_path)
    qsos = [make_classified_qso(qso_id=1234)]

    output_path = tmp_path / "sota_hunters.adi"
    service = HunterExportService(repository)

    result = service.export_hunters(
        qsos,
        "SOTA",
        output_path,
    )

    batch = repository.get_submission_batch(result.batch_id)

    assert batch["award"] == "SOTA"
    assert batch["destination"] == "Manual ADIF Export"
    assert batch["status"] == "exported"

    with repository.database.session() as connection:
        items = connection.execute(
            """
            SELECT wavelog_qso_id
            FROM submission_items
            WHERE batch_id = ?
            """,
            (result.batch_id,),
        ).fetchall()

    assert [item["wavelog_qso_id"] for item in items] == [1234]


def test_export_does_not_mark_batch_as_submitted(tmp_path):
    repository = make_repository(tmp_path)
    service = HunterExportService(repository)

    result = service.export_hunters(
        [make_classified_qso()],
        "SOTA",
        tmp_path / "sota.adi",
    )

    batch = repository.get_submission_batch(result.batch_id)

    assert batch["status"] == "exported"
    assert batch["submitted_at"] is None


def test_export_only_includes_sota_hunter_qsos(tmp_path):
    repository = make_repository(tmp_path)

    qsos = [
        make_classified_qso(
            qso_id=1001,
            award="SOTA",
            reference="VK3/VC-001",
        ),
        make_classified_qso(
            qso_id=1002,
            award="WWFF",
            reference="VKFF-1234",
        ),
        make_classified_qso(
            qso_id=1003,
            award="POTA",
            reference="VK-1234",
        ),
    ]

    output_path = tmp_path / "sota.adi"
    service = HunterExportService(repository)

    result = service.export_hunters(
        qsos,
        "SOTA",
        output_path,
    )

    exported = output_path.read_text(encoding="utf-8")

    assert result.qso_count == 1
    assert "<SOTA_REF:10>VK3/VC-001" in exported
    assert "VKFF-1234" not in exported
    assert "VK-1234" not in exported


def test_export_skips_previously_exported_qso_ids(tmp_path):
    repository = make_repository(tmp_path)
    service = HunterExportService(repository)

    first_result = service.export_hunters(
        [make_classified_qso(qso_id=1234)],
        "SOTA",
        tmp_path / "first.adi",
    )

    second_qsos = [
        make_classified_qso(qso_id=1234),
        make_classified_qso(qso_id=1235),
    ]

    second_result = service.export_hunters(
        second_qsos,
        "SOTA",
        tmp_path / "second.adi",
    )

    exported = (tmp_path / "second.adi").read_text(
        encoding="utf-8"
    )

    assert second_result.batch_id != first_result.batch_id
    assert second_result.qso_count == 1
    assert exported.count("<EOR>") == 1


def test_export_rejects_when_all_qsos_were_previously_exported(
    tmp_path,
):
    repository = make_repository(tmp_path)
    service = HunterExportService(repository)

    qsos = [make_classified_qso(qso_id=1234)]

    service.export_hunters(
        qsos,
        "SOTA",
        tmp_path / "first.adi",
    )

    second_path = tmp_path / "second.adi"

    with pytest.raises(
        HunterExportError,
        match="No new SOTA hunter QSOs",
    ):
        service.export_hunters(
            qsos,
            "SOTA",
            second_path,
        )

    assert not second_path.exists()


def test_export_history_is_scoped_to_destination(tmp_path):
    repository = make_repository(tmp_path)
    service = HunterExportService(repository)

    qsos = [make_classified_qso(qso_id=1234)]

    service.export_hunters(
        qsos,
        "SOTA",
        tmp_path / "first.adi",
        destination="Manual ADIF Export",
    )

    second_result = service.export_hunters(
        qsos,
        "SOTA",
        tmp_path / "second.adi",
        destination="Another Destination",
    )

    assert second_result.qso_count == 1


def test_export_empty_hunter_list_creates_no_file_or_batch(
    tmp_path,
):
    repository = make_repository(tmp_path)
    output_path = tmp_path / "empty.adi"

    service = HunterExportService(repository)

    with pytest.raises(
        HunterExportError,
        match="No hunter/chaser QSOs",
    ):
        service.export_hunters(
            [],
            "SOTA",
            output_path,
        )

    assert not output_path.exists()
    assert repository.list_submission_batches() == []


@pytest.mark.parametrize("award", ["POTA", "WWFF", "INVALID"])
def test_export_rejects_unsupported_award(tmp_path, award):
    repository = make_repository(tmp_path)
    output_path = tmp_path / "unsupported.adi"

    service = HunterExportService(repository)

    with pytest.raises(HunterExportError):
        service.export_hunters(
            [make_classified_qso()],
            award,
            output_path,
        )

    assert not output_path.exists()
    assert repository.list_submission_batches() == []


def test_database_does_not_store_qso_records(tmp_path):
    repository = make_repository(tmp_path)

    with repository.database.session() as connection:
        tables = {
            row["name"]
            for row in connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                """
            ).fetchall()
        }

    assert "submission_batches" in tables
    assert "submission_items" in tables
    assert "qsos" not in tables
    assert "award_references" not in tables
