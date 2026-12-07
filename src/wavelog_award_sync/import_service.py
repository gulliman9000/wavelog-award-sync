
from dataclasses import dataclass, field

from .adif import parse_adif
from .awards import classify_awards
from .repository import AwardRepository


@dataclass
class ADIFImportSummary:
    """Summary of importing an ADIF document."""

    total: int = 0
    imported: int = 0
    duplicates: int = 0
    already_imported: int = 0
    conflicts: int = 0
    errors: int = 0

    conflict_details: list[dict] = field(default_factory=list)
    error_details: list[dict] = field(default_factory=list)


class ADIFImportService:
    """Import complete ADIF documents into the award database."""

    def __init__(self, repository: AwardRepository):
        self.repository = repository

    def import_document(
        self,
        adif: str,
        source: str = "ADIF",
    ) -> ADIFImportSummary:
        """Parse and import every QSO in an ADIF document."""

        summary = ADIFImportSummary()

        # Parse the document.
        try:
            qsos = parse_adif(adif)
        except (TypeError, ValueError) as exc:
            summary.errors = 1
            summary.error_details.append({
                "record": None,
                "error": str(exc),
            })
            return summary

        summary.total = len(qsos)

        # Process each QSO independently.
        for index, qso in enumerate(qsos, start=1):
            try:
                classified = classify_awards(qso)

                result = self.repository.import_qso(
                    classified,
                    source=source,
                )

                if result.status == "imported":
                    summary.imported += 1

                elif result.status == "duplicate":
                    summary.duplicates += 1

                elif result.status == "already_imported":
                    summary.already_imported += 1

                elif result.status == "conflict":
                    summary.conflicts += 1
                    summary.conflict_details.append({
                        "record": index,
                        "qso_id": result.qso_id,
                        "message": result.message,
                        "conflicts": list(result.conflicts),
                    })

                else:
                    raise ValueError(
                        f"Unexpected import status: {result.status}"
                    )

            except Exception as exc:
                summary.errors += 1
                summary.error_details.append({
                    "record": index,
                    "error": str(exc),
                })

        return summary
