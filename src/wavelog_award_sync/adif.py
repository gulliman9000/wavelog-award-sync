
from decimal import Decimal, InvalidOperation

from .models import QSO


def _adif_field(name: str, value: object) -> str:
    """Format one ADIF field using its character length."""

    if value is None:
        return ""

    value = str(value).strip()

    if not value:
        return ""

    return f"<{name}:{len(value)}>{value}"


def _frequency_mhz(value: str) -> str:
    """Convert Wavelog frequency in Hz to ADIF MHz."""

    if not value:
        return ""

    try:
        frequency = Decimal(value) / Decimal("1000000")
    except InvalidOperation as exc:
        raise ValueError(
            f"Invalid Wavelog frequency: {value}"
        ) from exc

    return format(frequency.normalize(), "f")


def _qso_datetime(value: str) -> tuple[str, str]:
    """Convert Wavelog QSO timestamp to ADIF date and time."""

    from datetime import datetime

    try:
        timestamp = datetime.strptime(
            value.strip(),
            "%Y-%m-%d %H:%M:%S",
        )
    except ValueError as exc:
        raise ValueError(
            f"Invalid Wavelog QSO date/time: {value}"
        ) from exc

    return (
        timestamp.strftime("%Y%m%d"),
        timestamp.strftime("%H%M%S"),
    )


def qso_to_adif(
    qso: QSO,
    award: str,
    hunter_reference: str,
) -> str:
    """Convert a Wavelog QSO into an ADIF record."""

    award = award.strip().upper()

    reference_fields = {
        "SOTA": "SOTA_REF",
        "POTA": "POTA_REF",
        "WWFF": "SIG_INFO",
    }

    if award not in reference_fields:
        raise ValueError(f"Unsupported award: {award}")

    if not hunter_reference or not hunter_reference.strip():
        raise ValueError("Hunter reference must not be empty.")

    fields = qso.fields

    qso_date, time_on = _qso_datetime(
        str(fields.get("qso_date") or "")
    )

    record_fields = [
        ("CALL", qso.callsign),
        ("QSO_DATE", qso_date),
        ("TIME_ON", time_on),
        ("BAND", qso.band),
        ("MODE", qso.mode),
        ("FREQ", _frequency_mhz(qso.frequency)),
        ("SUBMODE", fields.get("submode")),
        ("RST_SENT", fields.get("rst_sent")),
        ("RST_RCVD", fields.get("rst_rcvd")),
        ("NAME", fields.get("name")),
        ("QTH", fields.get("qth")),
        ("GRIDSQUARE", fields.get("gridsquare")),
        ("COMMENT", fields.get("comment")),
        (reference_fields[award], hunter_reference.strip().upper()),
    ]

    return "".join(
        _adif_field(name, value)
        for name, value in record_fields
    ) + "<EOR>"


def create_adif_document(records: list[str]) -> str:
    """Create a complete ADIF 3.1.4 document."""

    header = (
        "ADIF Export\n"
        "<ADIF_VER:5>3.1.4\n"
        "<PROGRAMID:18>Wavelog Award Sync\n"
        "<EOH>\n"
    )

    return header + "".join(f"{record}\n" for record in records)
