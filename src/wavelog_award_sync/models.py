
from dataclasses import dataclass, field


@dataclass
class QSO:
    """A parsed amateur radio contact."""

    fields: dict[str, str]
    raw_adif: str

    @property
    def callsign(self) -> str:
        return self.fields.get("CALL", "").strip().upper()

    @property
    def qso_date(self) -> str:
        return self.fields.get("QSO_DATE", "").strip()

    @property
    def time_on(self) -> str:
        return self.fields.get("TIME_ON", "").strip()

    @property
    def band(self) -> str:
        return self.fields.get("BAND", "").strip().lower()

    @property
    def mode(self) -> str:
        return self.fields.get("MODE", "").strip().upper()

    @property
    def frequency(self) -> str:
        return self.fields.get("FREQ", "").strip()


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
