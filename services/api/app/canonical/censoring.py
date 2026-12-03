"""
Assay value censoring taxonomy (Sprint 3 Part 1, per explicit user
confirmation on canonical_assay_results design). Reuses the qualifier
DETECTION pattern already built in Part 2 (app/validation/domain/assay.py)
rather than redefining it -- this module only adds the additional
CLASSIFICATION step (which censoring_type) that Part 2 never needed.

Non-negotiable rule: a qualified value's censoring_type is only ever
resolved when the pattern is unambiguous. Anything ambiguous gets
'unknown' -- guessing a specific scientific meaning from an ambiguous token
like "ND" or "-" is exactly what the user's instructions forbid.
"""
from __future__ import annotations

from app.validation.domain.assay import CENSORED_TOKENS, QUALIFIER_PATTERN, classify_value


def classify_censoring_type(raw_value: str) -> str | None:
    """Returns None if the value isn't qualified at all (empty/numeric/
    non_numeric -- those aren't this function's concern). For a qualified
    value, returns one of: 'below_detection', 'above_detection', 'unknown'.
    'non_detect' is reserved in the DB taxonomy for a future case where lab
    metadata or explicit context confirms it -- nothing in this function
    produces it yet, since that would mean guessing from appearance alone.
    """
    kind = classify_value(raw_value)
    if kind != "qualified":
        return None

    v = raw_value.strip()

    if QUALIFIER_PATTERN.match(v):
        # "<0.01" -> below the reporting/detection limit. ">50" -> above the
        # upper reportable limit. Both are unambiguous, standard scientific
        # notation -- not a guess.
        return "below_detection" if v.startswith("<") else "above_detection"

    lowered = v.lower()
    if lowered == "bdl":
        # BDL literally expands to "Below Detection Limit" -- decoding a
        # standard, unambiguous abbreviation, not inferring meaning from
        # appearance.
        return "below_detection"

    # Everything else in CENSORED_TOKENS ("nd", "n/a", "na", "-", "--") is
    # genuinely ambiguous without source/lab context: "ND" alone could mean
    # not-detected (~below detection) or not-determined/not-done in some lab
    # reporting conventions; "-"/"n/a" could mean missing data entirely
    # rather than a real censored measurement. The user's instruction is
    # explicit: do not resolve these by appearance alone.
    assert lowered in CENSORED_TOKENS  # sanity: _classify_value's own contract
    return "unknown"
