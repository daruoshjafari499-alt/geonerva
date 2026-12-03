"""
Mapping Rule Registry (Sprint 2 Part 3 directive §6). Transparent,
deterministic, alias-based. No LLM, no opaque ML classifier -- every
suggestion here traces back to one dictionary lookup or one context rule
that can be printed as the `reason`.

Ambiguity handling (directive §11) is enforced here too: AMBIGUOUS_BARE_TOKENS
lists field names that must NEVER receive an automatic canonical mapping,
regardless of how tempting a superficial match looks (bare "Y" is not
automatically coordinate.latitude just because "Lat"/"Y" both showed up as
examples somewhere -- see ADR-0013 for why bare X/Y/Z/Depth/Value are
excluded from the alias dictionaries entirely rather than mapped with low
confidence).
"""

# --- Structural aliases (exact match after normalization) ---

SAMPLE_ID_ALIASES = {"sample id", "sampleid", "sample no", "sample number"}
HOLE_ID_ALIASES = {"hole id", "holeid", "hole no", "hole number"}
FROM_ALIASES = {"from", "from m", "depth from"}
TO_ALIASES = {"to", "to m", "depth to"}

COORDINATE_ALIASES: dict[str, str] = {
    "latitude": "coordinate.latitude",
    "lat": "coordinate.latitude",
    "longitude": "coordinate.longitude",
    "long": "coordinate.longitude",
    "lon": "coordinate.longitude",
    "lng": "coordinate.longitude",
    "easting": "coordinate.easting",
    "northing": "coordinate.northing",
}

# --- Assay element aliases: symbol and full commodity name both map to the
# same canonical field. Bare single-letter/ambiguous symbols (e.g. "S" for
# sulfur) are deliberately NOT included -- see canonical_schema.py, which
# doesn't define assay.sulfur in this initial registry either.

ELEMENT_ALIASES: dict[str, str] = {
    "au": "assay.gold", "gold": "assay.gold",
    "ag": "assay.silver", "silver": "assay.silver",
    "cu": "assay.copper", "copper": "assay.copper",
    "pb": "assay.lead", "lead": "assay.lead",
    "zn": "assay.zinc", "zinc": "assay.zinc",
    "fe": "assay.iron", "iron": "assay.iron",
    "as": "assay.arsenic", "arsenic": "assay.arsenic",
    "sb": "assay.antimony", "antimony": "assay.antimony",
    "mo": "assay.molybdenum", "molybdenum": "assay.molybdenum",
    "ni": "assay.nickel", "nickel": "assay.nickel",
    "co": "assay.cobalt", "cobalt": "assay.cobalt",
}

# Directive §11: these MUST resolve to needs_review with no canonical field
# assigned, however plausible a guess might look. Each has a documented
# reason -- printed verbatim as the mapping's `reason` field, never
# paraphrased into something more confident-sounding.
AMBIGUOUS_BARE_TOKENS: dict[str, str] = {
    "x": "Field name is ambiguous (could be a geographic X, local grid X, or an arbitrary numeric axis) and lacks sufficient contextual evidence.",
    "y": "Field name is ambiguous (could be a geographic Y, local grid Y, or an arbitrary numeric axis) and lacks sufficient contextual evidence.",
    "z": "Field name is ambiguous (could be elevation, a geological axis, or an arbitrary numeric value) and lacks sufficient contextual evidence.",
    "depth": "Field name 'Depth' is ambiguous (could be measured depth, vertical depth, sample depth, or elevation) and lacks sufficient contextual evidence.",
    "value": "Field name 'Value' carries no scientific meaning on its own.",
}
