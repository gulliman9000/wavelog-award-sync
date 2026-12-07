
from dataclasses import dataclass, field


@dataclass
class QSO:
    """A contact retrieved from Wavelog API v2."""

    wavelog_id: int
    fields: dict[str, object]

    @property
    def callsign(self) -> str:
        return str(self.fields.get("call") or "").strip().upper()

    @property
    def qso_date(self) -> str:
        value = str(self.fields.get("qso_date") or "").strip()
        return value.split(" ", 1)[0] if value else ""

    @property
    def time_on(self) -> str:
        value = str(self.fields.get("qso_date") or "").strip()

        if " " in value:
            return value.split(" ", 1)[1].replace(":", "")

        return ""

    @property
    def band(self) -> str:
        return str(self.fields.get("band") or "").strip().lower()

    @property
    def mode(self) -> str:
        return str(self.fields.get("mode") or "").strip().upper()

    @property
    def frequency(self) -> str:
        return str(self.fields.get("freq") or "").strip()


@dataclass
class AwardReferences:
    """Award references associated with a QSO."""

    hunter: str | None = None
    activator: str | None = None


@dataclass
class ClassifiedQSO:
    """A QSO together with its detected award references."""

    qso: QSO
    awards: dict[str, AwardReferences] = field(default_factory=dict)
