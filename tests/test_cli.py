
from wavelog_award_sync import cli
from wavelog_award_sync.import_service import ADIFImportSummary
from wavelog_award_sync.wavelog import WavelogAPIError
from types import SimpleNamespace


def test_run_sync_success(monkeypatch, capsys):
    class FakeSyncService:
        def sync(self):
            return ADIFImportSummary(
                total=10,
                imported=6,
                duplicates=3,
                already_imported=1,
            )

    class FakeSettings:
        @classmethod
        def from_env(cls):
            return SimpleNamespace(
                database_path="test.db",
    )

    class FakeDatabase:
        def __init__(self, path):
            self.path = path

        def initialize(self):
            pass

    monkeypatch.setattr(cli, "Settings", FakeSettings)
    monkeypatch.setattr(cli, "Database", FakeDatabase)
    monkeypatch.setattr(cli, "AwardRepository", lambda db: object())
    monkeypatch.setattr(
        cli,
        "ADIFImportService",
        lambda repository: object(),
    )
    monkeypatch.setattr(
        cli,
        "WavelogClient",
        lambda settings: object(),
    )
    monkeypatch.setattr(
        cli,
        "SyncService",
        lambda client, importer: FakeSyncService(),
    )

    result = cli.run_sync()

    output = capsys.readouterr().out

    assert result == 0
    assert "Total QSOs processed: 10" in output
    assert "New QSOs imported:   6" in output
    assert "Duplicates:          3" in output
    assert "Already imported:    1" in output


def test_run_sync_reports_api_error(monkeypatch, capsys):
    class FakeSettings:
        @classmethod
        def from_env(cls):
            return SimpleNamespace(
                database_path="test.db",
    )
    class FakeDatabase:
        def __init__(self, path):
            pass

        def initialize(self):
            pass

    class FakeSyncService:
        def sync(self):
            raise WavelogAPIError("Connection failed")

    monkeypatch.setattr(cli, "Settings", FakeSettings)
    monkeypatch.setattr(cli, "Database", FakeDatabase)
    monkeypatch.setattr(cli, "AwardRepository", lambda db: object())
    monkeypatch.setattr(
        cli,
        "ADIFImportService",
        lambda repository: object(),
    )
    monkeypatch.setattr(
        cli,
        "WavelogClient",
        lambda settings: object(),
    )
    monkeypatch.setattr(
        cli,
        "SyncService",
        lambda client, importer: FakeSyncService(),
    )

    result = cli.run_sync()

    output = capsys.readouterr().err

    assert result == 1
    assert "Connection failed" in output


def test_run_sync_reports_configuration_error(monkeypatch, capsys):
    def fail_settings():
        raise ValueError("Missing required configuration")

    monkeypatch.setattr(
        cli.Settings,
        "from_env",
        fail_settings,
    )

    result = cli.run_sync()

    output = capsys.readouterr().err

    assert result == 1
    assert "Missing required configuration" in output


def test_main_accepts_sync_command(monkeypatch):
    monkeypatch.setattr(
        "sys.argv",
        ["wavelog-award-sync", "sync"],
    )

    monkeypatch.setattr(cli, "run_sync", lambda: 0)

    assert cli.main() == 0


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
