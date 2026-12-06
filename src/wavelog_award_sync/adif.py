
import re

from .models import QSO


FIELD_TAG = re.compile(r"<([^<>]+)>", re.IGNORECASE)
RECORD_END = re.compile(r"<EOR\s*>", re.IGNORECASE)
HEADER_END = re.compile(r"<EOH\s*>", re.IGNORECASE)


def parse_fields(record: str) -> dict[str, str]:
    """Parse ADIF fields using their declared lengths."""
    fields = {}

    for match in FIELD_TAG.finditer(record):
        descriptor = match.group(1).strip()
        parts = descriptor.split(":")

        # Ignore structural tags and unsupported descriptors.
        if len(parts) < 2 or not parts[1].isdigit():
            continue

        name = parts[0].strip().upper()
        length = int(parts[1])

        if not name:
            continue

        value_start = match.end()
        value_end = value_start + length

        if value_end > len(record):
            raise ValueError(
                f"ADIF field {name} declares {length} characters, "
                "but the value is incomplete."
            )

        fields[name] = record[value_start:value_end].strip()

    return fields


def parse_adif(adif: str) -> list[QSO]:
    """Parse an ADIF document into individual QSOs."""
    if not isinstance(adif, str):
        raise TypeError("ADIF input must be a string.")

    # Remove the ADIF header, if present.
    header_match = HEADER_END.search(adif)

    if header_match:
        adif = adif[header_match.end():]

    qsos = []

    for record in RECORD_END.split(adif):
        record = record.strip()

        if not record:
            continue

        fields = parse_fields(record)

        if fields:
            qsos.append(
                QSO(
                    fields=fields,
                    raw_adif=record,
                )
            )

    return qsos
