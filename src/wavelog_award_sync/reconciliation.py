
from dataclasses import dataclass
from typing import Literal

from .models import ClassifiedQSO, AwardReferences


@dataclass(frozen=True)
class QSOIdentity:
    """Fields used to identify a contact across different ADIF sources."""

    callsign: str
    qso_date: str
    time_minute: str
    time_second: str | None
    band: str
    mode: str


@dataclass
class ReconciliationResult:
    """Outcome of comparing two classified QSOs."""

    status: Literal["different", "duplicate", "conflict"]
    merged: ClassifiedQSO | None = None
    conflicts: list[str] | None = None


def normalise_time(time_on: str) -> str:
    """
    Normalise ADIF time to HHMM.

    Accepts HHMM or HHMMSS.
    """
    value = time_on.strip()

    if not value.isdigit() or len(value) not in (4, 6):
        raise ValueError(f"Invalid ADIF TIME_ON value: {time_on!r}")

    hours = int(value[:2])
    minutes = int(value[2:4])

    if hours > 23 or minutes > 59:
        raise ValueError(f"Invalid ADIF TIME_ON value: {time_on!r}")

    if len(value) == 6 and int(value[4:6]) > 59:
        raise ValueError(f"Invalid ADIF TIME_ON value: {time_on!r}")

    return value[:4]


def qso_identity(classified: ClassifiedQSO) -> QSOIdentity:
    """Build a normalised identity for a classified QSO."""
    qso = classified.qso

    callsign = qso.callsign
    qso_date = qso.qso_date
    band = qso.band
    mode = qso.mode

    if not callsign:
        raise ValueError("QSO is missing CALL.")

    if len(qso_date) != 8 or not qso_date.isdigit():
        raise ValueError(f"Invalid ADIF QSO_DATE: {qso_date!r}")

    if not band:
        raise ValueError("QSO is missing BAND.")

    if not mode:
        raise ValueError("QSO is missing MODE.")

    time_value = qso.time_on.strip()
    time_minute = normalise_time(time_value)
    time_second = time_value[4:6] if len(time_value) == 6 else None

    return QSOIdentity(
        callsign=callsign,
        qso_date=qso_date,
        time_minute=time_minute,
        time_second=time_second,
        band=band.lower(),
        mode=mode.upper(),
    )

def reconcile_qsos(
    existing: ClassifiedQSO,
    incoming: ClassifiedQSO,
) -> ReconciliationResult:
    """
    Compare two QSOs and merge award references when safe.

    Different identities are separate contacts.
    Matching identities with conflicting references require review.
    Matching identities with compatible references can be merged.
    """
    old_identity = qso_identity(existing)
    new_identity = qso_identity(incoming)

    # Compare all identity fields except seconds first.
    same_minute_identity = (
        old_identity.callsign == new_identity.callsign
        and old_identity.qso_date == new_identity.qso_date
        and old_identity.time_minute == new_identity.time_minute
        and old_identity.band == new_identity.band
        and old_identity.mode == new_identity.mode
    )

    if not same_minute_identity:
        return ReconciliationResult(status="different")

    # When both sources provide seconds, they must agree.
    if (
        old_identity.time_second is not None
        and new_identity.time_second is not None
        and old_identity.time_second != new_identity.time_second
    ):
        return ReconciliationResult(status="different")

    merged_awards: dict[str, AwardReferences] = {}
    conflicts = []

    all_awards = set(existing.awards) | set(incoming.awards)

    for award in all_awards:
        old_refs = existing.awards.get(award, AwardReferences())
        new_refs = incoming.awards.get(award, AwardReferences())

        merged_hunter = old_refs.hunter or new_refs.hunter
        merged_activator = old_refs.activator or new_refs.activator

        if (
            old_refs.hunter
            and new_refs.hunter
            and old_refs.hunter.upper() != new_refs.hunter.upper()
        ):
            conflicts.append(
                f"{award} hunter reference differs: "
                f"{old_refs.hunter} vs {new_refs.hunter}"
            )

        if (
            old_refs.activator
            and new_refs.activator
            and old_refs.activator.upper() != new_refs.activator.upper()
        ):
            conflicts.append(
                f"{award} activator reference differs: "
                f"{old_refs.activator} vs {new_refs.activator}"
            )

        merged_awards[award] = AwardReferences(
            hunter=merged_hunter,
            activator=merged_activator,
        )

    if conflicts:
        return ReconciliationResult(
            status="conflict",
            conflicts=conflicts,
        )

    merged = ClassifiedQSO(
        qso=existing.qso,
        awards=merged_awards,
    )

    return ReconciliationResult(
        status="duplicate",
        merged=merged,
    )
