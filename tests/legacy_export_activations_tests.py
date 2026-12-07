
from pathlib import Path

import pytest

from wavelog_award_sync.adif import parse_adif
from wavelog_award_sync.awards import classify_awards
from wavelog_award_sync.database import Database
from wavelog_award_sync.repository import AwardRepository
from wavelog_award_sync.export_activations import (
    ActivationExportError,
    ActivationExportService,
)


def make_classified(time="082000"):
    adif = (
        "<CALL:5>VK2IO"
        "<QSO_DATE:8>20261205"
        f"<TIME_ON:{len(time)}>{time}"
        "<BAND:3>40m"
        "<MODE:3>SSB"
        "<MY_WWFF_REF:9>VKFF-1234"
        "<EOR>"
    )
    return classify_awards(parse_adif(adif)[0])


def make_repository(tmp_path):
    database = Database(tmp_path / "export_test.db")
    database.initialize()
    return AwardRepository(database)


def make_activation_with_qsos(repository, count=1):
    activation_id = repository.create_activation(
        "WWFF",
        "VKFF-1234",
        "20261205",
    )

    for index in range(count):
        time = f"08{20 + index:02d}00"
        classified = make_classified(time)
        qso_id = repository.create_qso(classified)
        repository.save_award_references(qso_id, classified)
        repository.assign_qso_to_activation(
            qso_id,
            "WWFF",
            activation_id,
        )

    return activation_id


def test_export_activation_creates_adif_file(tmp_path):
    repository = make_repository(tmp_path)
    activation_id = make_activation_with_qsos(repository, count=2)
    output_path = tmp_path / "activation.adi"

    service = ActivationExportService(repository)

    result = service.export_activation(activation_id, output_path)

    assert output_path.exists()
    assert result.qso_count == 2
    assert result.file_path == output_path
    assert result.batch_id is not None

    exported_qsos = parse_adif(output_path.read_text(encoding="utf-8"))

    assert len(exported_qsos) == 2
    assert exported_qsos[0].fields["MY_WWFF_REF"] == "VKFF-1234"
    assert exported_qsos[1].fields["MY_WWFF_REF"] == "VKFF-1234"


def test_export_preserves_original_qso_records(tmp_path):
    repository = make_repository(tmp_path)
    activation_id = make_activation_with_qsos(repository)
    output_path = tmp_path / "activation.adi"

    original = repository.list_activation_qsos(activation_id)[0]["raw_adif"]

    service = ActivationExportService(repository)
    service.export_activation(activation_id, output_path)

    exported = output_path.read_text(encoding="utf-8")

    assert original in exported


def test_export_creates_exported_submission_batch(tmp_path):
    repository = make_repository(tmp_path)
    activation_id = make_activation_with_qsos(repository)
    output_path = tmp_path / "activation.adi"

    service = ActivationExportService(repository)
    result = service.export_activation(activation_id, output_path)

    with repository.database.session() as connection:
        batch = connection.execute(
            "SELECT * FROM submission_batches WHERE id = ?",
            (result.batch_id,),
        ).fetchone()

        items = connection.execute(
            """
            SELECT award_reference_id
            FROM submission_items
            WHERE batch_id = ?
            """,
            (result.batch_id,),
        ).fetchall()

    assert batch["award"] == "WWFF"
    assert batch["activation_id"] == activation_id
    assert batch["status"] == "exported"
    assert len(items) == 1


def test_export_does_not_mark_batch_as_submitted(tmp_path):
    repository = make_repository(tmp_path)
    activation_id = make_activation_with_qsos(repository)
    output_path = tmp_path / "activation.adi"

    service = ActivationExportService(repository)
    result = service.export_activation(activation_id, output_path)

    with repository.database.session() as connection:
        batch = connection.execute(
            "SELECT status FROM submission_batches WHERE id = ?",
            (result.batch_id,),
        ).fetchone()

    assert batch["status"] == "exported"


def test_export_empty_activation_creates_no_file_or_batch(tmp_path):
    repository = make_repository(tmp_path)

    activation_id = repository.create_activation(
        "WWFF",
        "VKFF-1234",
        "20261205",
    )

    output_path = tmp_path / "empty.adi"
    service = ActivationExportService(repository)

    with pytest.raises(ActivationExportError):
        service.export_activation(activation_id, output_path)

    assert not output_path.exists()

    with repository.database.session() as connection:
        batch_count = connection.execute(
            "SELECT COUNT(*) FROM submission_batches"
        ).fetchone()[0]

    assert batch_count == 0
