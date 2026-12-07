
from dataclasses import dataclass
from pathlib import Path

from .repository import AwardRepository


class ActivationExportError(Exception):
    """Raised when an activation cannot be exported."""


@dataclass
class ActivationExportResult:
    batch_id: int
    file_path: Path
    qso_count: int


class ActivationExportService:
    """Generate ADIF exports for individual activations."""

    def __init__(self, repository: AwardRepository):
        self.repository = repository

    def export_activation(
        self,
        activation_id: int,
        output_path: str | Path,
        destination: str = "Manual ADIF Export",
    ) -> ActivationExportResult:
        """Export all QSOs assigned to an activation."""

        activation = self.repository.get_activation(activation_id)

        if activation is None:
            raise ActivationExportError(
                "Activation does not exist."
            )

        qsos = self.repository.list_activation_qsos(activation_id)

        if not qsos:
            raise ActivationExportError(
                "Cannot export an activation with no assigned QSOs."
            )

        output_path = Path(output_path)

        header = (
            "ADIF Export\n"
            "<ADIF_VER:5>3.1.4\n"
            "<PROGRAMID:18>Wavelog Award Sync\n"
            "<EOH>\n"
        )

        records = []

        for qso in qsos:
            raw_adif = qso["raw_adif"].strip()
            records.append(f"{raw_adif}\n<EOR>\n")

        adif_document = header + "".join(records)

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        output_path.write_text(
            adif_document,
            encoding="utf-8",
        )

        batch_id = self.repository.create_submission_batch(
            award=activation["award"],
            destination=destination,
            activation_id=activation_id,
            status="exported",
        )

        for qso in qsos:
            self.repository.add_submission_item(
                batch_id,
                qso["award_reference_id"],
            )

        return ActivationExportResult(
            batch_id=batch_id,
            file_path=output_path,
            qso_count=len(qsos),
        )
