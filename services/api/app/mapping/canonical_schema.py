"""
Canonical Schema Registry (Sprint 2 Part 3 directive §13) -- the foundation
of GeoNerva's Universal Mining Data Model, NOT the complete model. Every
canonical field the mapping engine can ever suggest must be listed here
first, same enforcement pattern as the validation engine's rule registry
(app/validation/rules.py).
"""

CANONICAL_FIELDS: dict[str, dict] = {
    "sample_id": {"category": "identifier", "canonical_type": "identifier"},
    "drillhole.hole_id": {"category": "drillhole", "canonical_type": "identifier"},
    "drillhole.from": {"category": "drillhole", "canonical_type": "interval_depth"},
    "drillhole.to": {"category": "drillhole", "canonical_type": "interval_depth"},
    "coordinate.latitude": {"category": "coordinate", "canonical_type": "coordinate"},
    "coordinate.longitude": {"category": "coordinate", "canonical_type": "coordinate"},
    "coordinate.easting": {"category": "coordinate", "canonical_type": "coordinate"},
    "coordinate.northing": {"category": "coordinate", "canonical_type": "coordinate"},
    "assay.gold": {"category": "assay", "canonical_type": "numeric", "element_symbol": "Au"},
    "assay.silver": {"category": "assay", "canonical_type": "numeric", "element_symbol": "Ag"},
    "assay.copper": {"category": "assay", "canonical_type": "numeric", "element_symbol": "Cu"},
    "assay.lead": {"category": "assay", "canonical_type": "numeric", "element_symbol": "Pb"},
    "assay.zinc": {"category": "assay", "canonical_type": "numeric", "element_symbol": "Zn"},
    "assay.iron": {"category": "assay", "canonical_type": "numeric", "element_symbol": "Fe"},
    "assay.arsenic": {"category": "assay", "canonical_type": "numeric", "element_symbol": "As"},
    "assay.antimony": {"category": "assay", "canonical_type": "numeric", "element_symbol": "Sb"},
    "assay.molybdenum": {"category": "assay", "canonical_type": "numeric", "element_symbol": "Mo"},
    "assay.nickel": {"category": "assay", "canonical_type": "numeric", "element_symbol": "Ni"},
    "assay.cobalt": {"category": "assay", "canonical_type": "numeric", "element_symbol": "Co"},
    # Deliberately NOT included yet (future expansion, directive §13):
    # geology, lithology, alteration, structure, mineralization, geophysics,
    # remote sensing, surveying, density, QA/QC, metallurgy, resources.
}


def canonical_field(name: str) -> dict:
    if name not in CANONICAL_FIELDS:
        raise KeyError(f"Unregistered canonical field: {name!r} -- add it to CANONICAL_FIELDS first")
    return CANONICAL_FIELDS[name]
