
from types import SimpleNamespace

from wavelog_award_sync import cli
from wavelog_award_sync.models import (
    QSO,
    AwardReferences,
    ClassifiedQSO,
)
from wavelog_award_sync.wavelog import WavelogAPIError


def make_classified_qso():
    return ClassifiedQSO(
        qso=QSO(
            wavelog_id=1234,
            fields={
                "call": "VK2IO",
                "qso_date": "2026-12-05 08:20:00",
                "band": "40m",
                "mode": "SSB",
                "freq": "7144000",
            },
        ),
        awards={
            "SOTA": AwardReferences(hunter="VK3/VC-001"),
        },
    )


def test_run_sync_success(monkeypatch, capsys):
    class FakeSyncService:
        def sync(self):
            return [
                make_classified_qso(),
                make_classified_qso(),
            ]

    monkeypatch.setattr(
        cli,
        "create_sync_service",
        lambda: FakeSyncService(),
    )

    result = cli.run_sync()
    output = capsys.readouterr().out

    assert result == 0
    assert "QSOs retrieved: 2" in output
    assert "SOTA: 2" in output
    assert "none were stored in SQLite" in output


def test_run_sync_reports_api_error(monkeypatch, capsys):
    class FakeSyncService:
        def sync(self):
            raise WavelogAPIError("Connection failed")

    monkeypatch.setattr(
        cli,
        "create_sync_service",
        lambda: FakeSyncService(),
    )

    result = cli.run_sync()
    output = capsys.readouterr().err

    assert result == 1
    assert "Connection failed" in output


def test_run_sync_reports_configuration_error(monkeypatch, capsys):
    def fail_service():
        raise ValueError("Missing required configuration")

    monkeypatch.setattr(
        cli,
        "create_sync_service",
        fail_service,
    )

    result = cli.run_sync()
    output = capsys.readouterr().err

    assert result == 1
    assert "Missing required configuration" in output


def test_run_status_empty(monkeypatch, capsys):
    monkeypatch.setattr(
        cli,
        "create_repository",
        lambda: SimpleNamespace(list_submission_batches=lambda: []),
    )

    result = cli.run_status()
    output = capsys.readouterr().out

    assert result == 0
    assert "No submission batches found" in output


def test_run_status_displays_batches(monkeypatch, capsys):
    batches = [
        {
            "id": 1,
            "award": "SOTA",
            "destination": "Manual ADIF Export",
            "status": "exported",
            "created_at": "2026-12-07T10:00:00Z",
        }
    ]

    monkeypatch.setattr(
        cli,
        "create_repository",
        lambda: SimpleNamespace(
            list_submission_batches=lambda: batches
        ),
    )

    result = cli.run_status()
    output = capsys.readouterr().out

    assert result == 0
    assert "Manual ADIF Export" in output
    assert "SOTA" in output
    assert "exported" in output


def test_run_export_hunters_success(monkeypatch, capsys, tmp_path):
    qso = make_classified_qso()

    class FakeSyncService:
        def sync(self):
            return [qso]

    class FakeExportService:
        def __init__(self, repository):
            pass

        def export_hunters(
            self,
            qsos,
            award,
            output_path,
            destination,
        ):
            assert qsos == [qso]
            assert award == "SOTA"
            assert destination == "Manual ADIF Export"

            return SimpleNamespace(
                batch_id=5,
                file_path=tmp_path / "sota.adi",
                qso_count=1,
            )

    monkeypatch.setattr(cli, "create_repository", lambda: object())
    monkeypatch.setattr(
        cli,
        "create_sync_service",
        lambda: FakeSyncService(),
    )
    monkeypatch.setattr(
        cli,
        "HunterExportService",
        FakeExportService,
    )

    result = cli.run_export_hunters(
        "SOTA",
        tmp_path / "sota.adi",
    )

    output = capsys.readouterr().out

    assert result == 0
    assert "QSOs exported: 1" in output
    assert "Batch ID:      5" in output
    assert "not yet submitted" in output


def test_run_export_hunters_reports_no_new_qsos(
    monkeypatch,
    capsys,
    tmp_path,
):
    class FakeSyncService:
        def sync(self):
            return []

    monkeypatch.setattr(cli, "create_repository", lambda: object())
    monkeypatch.setattr(
        cli,
        "create_sync_service",
        lambda: FakeSyncService(),
    )

    class FakeExportService:
        def __init__(self, repository):
            pass

        def export_hunters(self, *args, **kwargs):
            from wavelog_award_sync.export_hunters import HunterExportError

            raise HunterExportError("No hunter/chaser QSOs found for SOTA.")

    monkeypatch.setattr(
        cli,
        "HunterExportService",
        FakeExportService,
    )

    result = cli.run_export_hunters(
        "SOTA",
        tmp_path / "sota.adi",
    )

    output = capsys.readouterr().err

    assert result == 1
    assert "No hunter/chaser QSOs found" in output


def test_main_accepts_sync_command(monkeypatch):
    monkeypatch.setattr(
        "sys.argv",
        ["wavelog-award-sync", "sync"],
    )
    monkeypatch.setattr(cli, "run_sync", lambda: 0)

    assert cli.main() == 0


def test_main_accepts_status_command(monkeypatch):
    monkeypatch.setattr(
        "sys.argv",
        ["wavelog-award-sync", "status"],
    )
    monkeypatch.setattr(cli, "run_status", lambda: 0)

    assert cli.main() == 0


def test_main_accepts_export_hunters_command(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "sys.argv",
        [
            "wavelog-award-sync",
            "export-hunters",
            "SOTA",
            str(tmp_path / "sota.adi"),
        ],
    )

    calls = []

    def fake_export(award, output_path, destination):
        calls.append((award, output_path, destination))
        return 0

    monkeypatch.setattr(
        cli,
        "run_export_hunters",
        fake_export,
    )

    assert cli.main() == 0
    assert calls == [
        ("SOTA", str(tmp_path / "sota.adi"), "Manual ADIF Export")
    ]


def test_main_accepts_custom_destination(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "sys.argv",
        [
            "wavelog-award-sync",
            "export-hunters",
            "SOTA",
            str(tmp_path / "sota.adi"),
            "--destination",
            "SOTA Manual",
        ],
    )

    calls = []

    def fake_export(award, output_path, destination):
        calls.append(destination)
        return 0

    monkeypatch.setattr(
        cli,
        "run_export_hunters",
        fake_export,
    )

    assert cli.main() == 0
    assert calls == ["SOTA Manual"]


def test_main_rejects_unknown_command(monkeypatch):
    monkeypatch.setattr(
        "sys.argv",
        ["wavelog-award-sync", "invalid"],
    )

    try:
        cli.main()
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("Expected argparse to reject the command")


def test_main_rejects_export_without_required_arguments(monkeypatch):
    monkeypatch.setattr(
        "sys.argv",
        ["wavelog-award-sync", "export-hunters"],
    )

    try:
        cli.main()
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("Expected argparse to reject missing arguments")


def test_main_rejects_extra_sync_arguments(monkeypatch):
    monkeypatch.setattr(
        "sys.argv",
        ["wavelog-award-sync", "sync", "SOTA"],
    )

    try:
        cli.main()
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("Expected argparse to reject extra arguments")
