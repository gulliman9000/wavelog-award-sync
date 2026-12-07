
import argparse
import sys
from pathlib import Path

from .config import Settings
from .database import Database
from .export_hunters import (
    HunterExportError,
    HunterExportService,
)
from .repository import AwardRepository
from .sync_service import SyncService
from .wavelog import WavelogAPIError, WavelogClient


def create_repository() -> AwardRepository:
    """Create and initialise the submission metadata repository."""

    settings = Settings.from_env()
    database = Database(settings.database_path)
    database.initialize()

    return AwardRepository(database)


def create_sync_service() -> SyncService:
    """Create a Wavelog-backed sync service."""

    settings = Settings.from_env()
    return SyncService(WavelogClient(settings))


def run_sync() -> int:
    """Retrieve and classify recent Wavelog contacts."""

    try:
        sync_service = create_sync_service()

        print("Retrieving Wavelog contacts...")

        qsos = sync_service.sync()

        award_counts = {
            "POTA": 0,
            "SOTA": 0,
            "WWFF": 0,
        }

        for item in qsos:
            for award, references in item.awards.items():
                if references.hunter:
                    award_counts[award] += 1

        print("\nWavelog retrieval complete.")
        print(f"QSOs retrieved: {len(qsos)}")

        print("\nHunter references:")
        for award, count in award_counts.items():
            print(f"  {award}: {count}")

        print("\nQSO records remain in memory; none were stored in SQLite.")

        return 0

    except (ValueError, WavelogAPIError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    except Exception as exc:
        print(f"Unexpected error: {exc}", file=sys.stderr)
        return 1


def run_status() -> int:
    """Display submission batch status."""

    try:
        repository = create_repository()
        batches = repository.list_submission_batches()

        print("\nWavelog Award Sync — Submission Status")
        print("=" * 42)

        if not batches:
            print("\nNo submission batches found.")
            return 0

        print(
            f"\n{'ID':<6} {'Award':<8} {'Destination':<24} "
            f"{'Status':<12} {'Created':<20}"
        )
        print("-" * 76)

        for batch in batches:
            print(
                f"{batch['id']:<6} "
                f"{batch['award']:<8} "
                f"{batch['destination'][:23]:<24} "
                f"{batch['status']:<12} "
                f"{batch['created_at']:<20}"
            )

        return 0

    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def run_export_hunters(
    award: str,
    output_path: str | Path,
    destination: str = "Manual ADIF Export",
) -> int:
    """Retrieve and export hunter QSOs for an award."""

    try:
        repository = create_repository()
        sync_service = create_sync_service()

        print("Retrieving recent Wavelog contacts...")

        qsos = sync_service.sync()

        print(f"QSOs retrieved: {len(qsos)}")
        print(f"Preparing {award.upper()} hunter export...")

        export_service = HunterExportService(repository)

        result = export_service.export_hunters(
            qsos,
            award,
            output_path,
            destination=destination,
        )

        print("\nHunter/chaser export complete.")
        print(f"Award:         {award.upper()}")
        print(f"QSOs exported: {result.qso_count}")
        print(f"ADIF file:     {result.file_path}")
        print(f"Batch ID:      {result.batch_id}")
        print(f"Destination:   {destination}")
        print("Status: Exported (not yet submitted)")

        return 0

    except (ValueError, WavelogAPIError, HunterExportError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    except Exception as exc:
        print(f"Unexpected error: {exc}", file=sys.stderr)
        return 1


def main() -> int:
    """Command-line entry point."""

    parser = argparse.ArgumentParser(
        description="Retrieve Wavelog contacts and export award records."
    )

    parser.add_argument(
        "command",
        choices=[
            "sync",
            "status",
            "export-hunters",
        ],
        help="Operation to perform.",
    )

    parser.add_argument(
        "award",
        nargs="?",
        help="Award name for hunter export (currently SOTA).",
    )

    parser.add_argument(
        "output_path",
        nargs="?",
        help="Destination path for the ADIF export.",
    )

    parser.add_argument(
        "--destination",
        default=None,
        help="Submission destination.",
    )

    args = parser.parse_args()

    if args.command == "sync":
        if args.award is not None or args.output_path is not None:
            parser.error("sync does not accept additional arguments.")

        if args.destination is not None:
            parser.error("sync does not accept --destination.")

        return run_sync()

    if args.command == "status":
        if args.award is not None or args.output_path is not None:
            parser.error("status does not accept additional arguments.")

        if args.destination is not None:
            parser.error("status does not accept --destination.")

        return run_status()

    if args.command == "export-hunters":
        if args.award is None or args.output_path is None:
            parser.error(
                "export-hunters requires an award and output path."
            )

        return run_export_hunters(
            args.award,
            args.output_path,
            args.destination or "Manual ADIF Export",
        )

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
