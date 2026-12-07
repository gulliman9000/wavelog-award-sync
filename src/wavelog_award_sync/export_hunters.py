
from dataclasses import dataclass
from pathlib import Path

from .adif import create_adif_document, qso_to_adif
from .models import ClassifiedQSO
from .repository import AwardRepository


class HunterExportError(Exception):
    """Raised when hunter QSOs cannot be exported."""


@dataclass
class HunterExportResult:
    batch_id: int
    file_path: Path
    qso_count: int


class HunterExportService:
    """Generate ADIF exports for hunter/chaser QSOs."""

    def __init__(self, repository: AwardRepository):
        self.repository = repository

    def export_hunters(
        self,
        qsos: list[ClassifiedQSO],
        award: str,
        output_path: str | Path,
        destination: str = "Manual ADIF Export",
    ) -> HunterExportResult:
        """Export eligible hunter QSOs without storing QSO records."""

        award = award.strip().upper()
        destination = destination.strip()

        # Only SOTA manual ADIF export is currently supported.
        if award != "SOTA":
            raise HunterExportError(
                "Only SOTA hunter ADIF export is currently supported."
            )

        if not destination:
            raise HunterExportError(
                "Destination must not be empty."
            )

        # Select QSOs with a hunter reference for this award.
        eligible_qsos = [
            item
            for item in qsos
            if (
                item.awards.get(award)
                and item.awards[award].hunter
            )
        ]

        if not eligible_qsos:
            raise HunterExportError(
                f"No hunter/chaser QSOs found for {award}."
            )

        # Exclude contacts already exported to this destination.
        previously_exported = (
            self.repository.get_previously_exported_qso_ids(
                award,
                destination,
            )
        )

        new_qsos = [
            item
            for item in eligible_qsos
            if item.qso.wavelog_id not in previously_exported
        ]

        if not new_qsos:
            raise HunterExportError(
                f"No new {award} hunter QSOs to export."
            )

        # Generate all records before writing the file.
        try:
            records = [
                qso_to_adif(
                    item.qso,
                    award,
                    item.awards[award].hunter,
                )
                for item in new_qsos
            ]

            adif_document = create_adif_document(records)

        except (ValueError, TypeError) as exc:
            raise HunterExportError(
                f"Unable to generate {award} ADIF: {exc}"
            ) from exc

        output_path = Path(output_path)

        try:
            output_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            output_path.write_text(
                adif_document,
                encoding="utf-8",
            )

        except OSError as exc:
            raise HunterExportError(
                f"Unable to write ADIF export: {exc}"
            ) from exc

        # Track the export using Wavelog IDs only.
        batch_id = self.repository.create_submission_batch(
            award=award,
            destination=destination,
            status="draft",
        )

        for item in new_qsos:
            self.repository.add_submission_item(
                batch_id,
                item.qso.wavelog_id,
            )

        self.repository.update_submission_batch_status(
            batch_id,
            "exported",
        )

        return HunterExportResult(
            batch_id=batch_id,
            file_path=output_path,
            qso_count=len(new_qsos),
        )
