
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


def identify_generic_award(fields: dict[str, str]) -> str | None:
    """Identify an award from generic ADIF SIG fields."""
    sig = fields.get("SIG", "").strip().upper()

    if sig in GENERIC_AWARD_NAMES:
        return GENERIC_AWARD_NAMES[sig]

    # VKFF is a WWFF reference prefix.
    for field in ("SIG_INFO", "MY_SIG_INFO"):
        reference = fields.get(field, "").strip().upper()

        if reference.startswith(("VKFF-", "WWFF-")):
            return "WWFF"

    return None


def classify_awards(qso: QSO) -> ClassifiedQSO:
    """
    Identify award references and their roles.

    Explicit contacted-station references are hunter references.
    MY_* references are activator references.
    """
    fields = qso.fields
    awards: dict[str, AwardReferences] = {}

    for award, (hunter_field, activator_field) in AWARD_FIELDS.items():
        hunter = fields.get(hunter_field, "").strip() or None
        activator = fields.get(activator_field, "").strip() or None

        if hunter or activator:
            awards[award] = AwardReferences(
                hunter=hunter,
                activator=activator,
            )

    generic_award = identify_generic_award(fields)

    if generic_award:
        references = awards.setdefault(
            generic_award,
            AwardReferences(),
        )

        generic_hunter = fields.get("SIG_INFO", "").strip()
        generic_activator = fields.get("MY_SIG_INFO", "").strip()

        if generic_hunter and not references.hunter:
            references.hunter = generic_hunter

        if generic_activator and not references.activator:
            references.activator = generic_activator

    return ClassifiedQSO(qso=qso, awards=awards)
