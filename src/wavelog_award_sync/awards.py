
from .models import QSO, AwardReferences, ClassifiedQSO


AWARD_FIELDS = {
    "WWFF": "wwff_ref",
    "POTA": "pota_ref",
    "SOTA": "sota_ref",
}

GENERIC_AWARD_NAMES = {
    "WWFF": "WWFF",
    "POTA": "POTA",
    "SOTA": "SOTA",
}


def identify_generic_award(sig: str, sig_info: str) -> str | None:
    """Identify an award from a generic SIG/SIG_INFO pair."""

    sig = str(sig or "").strip().upper()
    sig_info = str(sig_info or "").strip().upper()

    if sig in GENERIC_AWARD_NAMES:
        return GENERIC_AWARD_NAMES[sig]

    if sig_info.startswith(("VKFF-", "WWFF-")):
        return "WWFF"

    return None


def classify_awards(qso: QSO) -> ClassifiedQSO:
    """
    Identify hunter award references from a Wavelog JSON QSO.

    Explicit award-specific fields are processed first.
    Generic SIG/SIG_INFO fields provide a fallback.
    """

    fields = qso.fields
    awards: dict[str, AwardReferences] = {}

    # Process explicit award-specific hunter fields.
    for award, field_name in AWARD_FIELDS.items():
        reference = str(fields.get(field_name) or "").strip() or None

        if reference:
            awards[award] = AwardReferences(hunter=reference)

    # Process generic hunter fields.
    hunter_reference = str(
        fields.get("sig_info") or ""
    ).strip()

    hunter_award = identify_generic_award(
        str(fields.get("sig") or ""),
        hunter_reference,
    )

    if hunter_award and hunter_reference:
        references = awards.setdefault(
            hunter_award,
            AwardReferences(),
        )

        if not references.hunter:
            references.hunter = hunter_reference

    return ClassifiedQSO(qso=qso, awards=awards)
