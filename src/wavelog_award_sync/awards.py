
from .models import QSO, AwardReferences, ClassifiedQSO


AWARD_FIELDS = {
    "WWFF": ("WWFF_REF", "MY_WWFF_REF"),
    "POTA": ("POTA_REF", "MY_POTA_REF"),
    "SOTA": ("SOTA_REF", "MY_SOTA_REF"),
}

GENERIC_AWARD_NAMES = {
    "WWFF": "WWFF",
    "POTA": "POTA",
    "SOTA": "SOTA",
}


def identify_generic_award(sig: str, sig_info: str) -> str | None:
    """Identify an award from a generic ADIF SIG/SIG_INFO pair."""
    sig = sig.strip().upper()
    sig_info = sig_info.strip().upper()

    if sig in GENERIC_AWARD_NAMES:
        return GENERIC_AWARD_NAMES[sig]

    # VKFF is a WWFF reference prefix.
    if sig_info.startswith(("VKFF-", "WWFF-")):
        return "WWFF"

    return None


def classify_awards(qso: QSO) -> ClassifiedQSO:
    """
    Identify award references and their roles.

    Explicit award-specific fields are processed first.
    Generic SIG/SIG_INFO fields identify hunter references.
    Generic MY_SIG/MY_SIG_INFO fields identify activator references.
    """
    fields = qso.fields
    awards: dict[str, AwardReferences] = {}

    # Process explicit award-specific fields.
    for award, (hunter_field, activator_field) in AWARD_FIELDS.items():
        hunter = fields.get(hunter_field, "").strip() or None
        activator = fields.get(activator_field, "").strip() or None

        if hunter or activator:
            awards[award] = AwardReferences(
                hunter=hunter,
                activator=activator,
            )

    # Process the generic hunter fields.
    hunter_award = identify_generic_award(
        fields.get("SIG", ""),
        fields.get("SIG_INFO", ""),
    )

    if hunter_award:
        references = awards.setdefault(
            hunter_award,
            AwardReferences(),
        )

        generic_hunter = fields.get("SIG_INFO", "").strip()

        if generic_hunter and not references.hunter:
            references.hunter = generic_hunter

    # Process the generic activator fields independently.
    activator_award = identify_generic_award(
        fields.get("MY_SIG", ""),
        fields.get("MY_SIG_INFO", ""),
    )

    if activator_award:
        references = awards.setdefault(
            activator_award,
            AwardReferences(),
        )

        generic_activator = fields.get("MY_SIG_INFO", "").strip()

        if generic_activator and not references.activator:
            references.activator = generic_activator

    return ClassifiedQSO(qso=qso, awards=awards)
