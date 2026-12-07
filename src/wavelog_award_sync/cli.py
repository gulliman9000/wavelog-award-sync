
import argparse
import sys

from .config import Settings
from .database import Database
from .import_service import ADIFImportService
from .repository import AwardRepository
from .sync_service import SyncService
from .wavelog import WavelogAPIError, WavelogClient

from .status import get_database_status


def run_sync() -> int:
    """Run a Wavelog synchronisation."""

    try:
        settings = Settings.from_env()

        database = Database(settings.database_path)
        database.initialize()

        repository = AwardRepository(database)
        import_service = ADIFImportService(repository)
        wavelog_client = WavelogClient(settings)

        sync_service = SyncService(
            wavelog_client,
            import_service,
        )

        print("Starting Wavelog synchronisation...")

        result = sync_service.sync()

        print("\nSynchronisation complete.")
        print(f"Total QSOs processed: {result.total}")
        print(f"New QSOs imported:   {result.imported}")
        print(f"Duplicates:          {result.duplicates}")
        print(f"Already imported:    {result.already_imported}")
        print(f"Conflicts:           {result.conflicts}")
        print(f"Errors:              {result.errors}")

        return 0 if result.errors == 0 and result.conflicts == 0 else 1

    except (ValueError, WavelogAPIError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    except Exception as exc:
        print(f"Unexpected error: {exc}", file=sys.stderr)
        return 1


def run_status() -> int:
    """Display the current database status."""

    try:
        settings = Settings.from_env()
        database = Database(settings.database_path)
        database.initialize()

        status = get_database_status(database)

        print("\nWavelog Award Sync — Database Status")
        print("=" * 42)

        print(f"\nTotal QSOs: {status.total_qsos}")

        print("\nHunter references:")
        for award, count in status.hunter_references.items():
            print(f"  {award}: {count}")

        print("\nActivator references:")
        for award, count in status.activator_references.items():
            print(f"  {award}: {count}")

        print("\nActivator reference assignments:")
        for award in status.activator_references:
            assigned = status.assigned_activator_references[award]
            unassigned = status.unassigned_activator_references[award]

            print(f"  {award}:")
            print(f"    Assigned:   {assigned}")
            print(f"    Unassigned: {unassigned}")

        print("\nActivation records:")
        for award, count in status.activations.items():
            print(f"  {award}: {count}")

        print("\nSubmission batches:")
        for award, batches in status.submission_batches.items():
            print(f"  {award}:")
            if not batches:
                print("    None")
            else:
                for batch_status, count in batches.items():
                    print(f"    {batch_status}: {count}")

        return 0

    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
 


def main() -> int:
    """Command-line entry point."""

    parser = argparse.ArgumentParser(
        description="Synchronise Wavelog contacts with award records."
    )

    parser.add_argument(
        "command",
        choices=["sync", "status"],
        help="Operation to perform.",
    )

    args = parser.parse_args()

    if args.command == "sync":
        return run_sync()

    if args.command == "status":
        return run_status()

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
