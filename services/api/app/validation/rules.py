"""
Rule registry (Sprint 2 Part 2 directive §11).

Every rule_code used anywhere in the validation engine must be registered
here with its category, default severity, and a human-readable description.
This is a lookup table, not executable logic -- validators reference these
codes, they don't redefine them inline, so the set of possible findings stays
enumerable and auditable in one place.

`applicable_dataset_types` is informational (for future UI/filtering); it
does not gate whether a validator runs.
"""
from app.validation.types import Severity

RULES: dict[str, dict] = {
    # --- File validation ---
    "FILE_EMPTY": {"category": "file", "severity": Severity.ERROR,
                   "description": "The uploaded file has zero bytes."},
    "FILE_TOO_LARGE_FOR_SYNC_VALIDATION": {"category": "file", "severity": Severity.WARNING,
                   "description": "File exceeds the synchronous validation size threshold."},
    "UNSUPPORTED_FILE_TYPE": {"category": "file", "severity": Severity.ERROR,
                   "description": "File extension/MIME type is not supported for structural validation."},

    # --- Structural validation ---
    "MALFORMED_TABULAR_STRUCTURE": {"category": "structure", "severity": Severity.ERROR,
                   "description": "The file could not be parsed as tabular data."},
    "NO_COLUMNS_DETECTED": {"category": "structure", "severity": Severity.ERROR,
                   "description": "No columns were detected in the file."},
    "NO_ROWS_DETECTED": {"category": "structure", "severity": Severity.WARNING,
                   "description": "The file has a header but no data rows."},
    "DUPLICATE_COLUMN_NAME": {"category": "structure", "severity": Severity.ERROR,
                   "description": "Two or more columns share the same name."},
    "EMPTY_COLUMN": {"category": "structure", "severity": Severity.INFO,
                   "description": "A column contains no non-null values."},
    "EMPTY_ROW": {"category": "structure", "severity": Severity.INFO,
                   "description": "A row contains no non-null values."},

    # --- Data quality ---
    "NULL_VALUES_PRESENT": {"category": "data_quality", "severity": Severity.INFO,
                   "description": "A column contains one or more null/blank values."},
    "DUPLICATE_ROW": {"category": "data_quality", "severity": Severity.WARNING,
                   "description": "Two or more rows are fully identical."},
    "INCONSISTENT_DATA_TYPE": {"category": "data_quality", "severity": Severity.WARNING,
                   "description": "A column mixes numeric and non-numeric values unexpectedly."},

    # --- Classification (non-authoritative) ---
    "POSSIBLE_ASSAY_DATASET": {"category": "classification", "severity": Severity.INFO,
                   "description": "Column names suggest this may be an assay/geochemistry dataset. Not confirmed."},
    "POSSIBLE_DRILLHOLE_DATASET": {"category": "classification", "severity": Severity.INFO,
                   "description": "Column names suggest this may be a drillhole/logging dataset. Not confirmed."},

    # --- Assay domain ---
    "MISSING_SAMPLE_ID": {"category": "assay", "severity": Severity.ERROR,
                   "description": "A row is missing its sample identifier."},
    "DUPLICATE_SAMPLE_ID": {"category": "assay", "severity": Severity.WARNING,
                   "description": "The same sample identifier appears more than once."},
    "NON_NUMERIC_ASSAY_VALUE": {"category": "assay", "severity": Severity.WARNING,
                   "description": "An assay value column contains a value that isn't numeric or a recognized qualifier."},
    "QUALIFIED_ASSAY_VALUE": {"category": "assay", "severity": Severity.INFO,
                   "description": "A censored/qualified value (e.g. <0.01, BDL, ND) was found and preserved as-is, not interpreted."},
    "EMPTY_ASSAY_VALUE": {"category": "assay", "severity": Severity.INFO,
                   "description": "An assay value cell is empty."},

    # --- Coordinate domain ---
    "MISSING_COORDINATE": {"category": "coordinate", "severity": Severity.WARNING,
                   "description": "A row is missing one or more coordinate values."},
    "NON_NUMERIC_COORDINATE": {"category": "coordinate", "severity": Severity.ERROR,
                   "description": "A coordinate field contains a non-numeric value."},
    "INVALID_LATITUDE": {"category": "coordinate", "severity": Severity.ERROR,
                   "description": "Latitude is outside the valid range [-90, 90]."},
    "INVALID_LONGITUDE": {"category": "coordinate", "severity": Severity.ERROR,
                   "description": "Longitude is outside the valid range [-180, 180]."},
    "DUPLICATE_COORDINATE": {"category": "coordinate", "severity": Severity.INFO,
                   "description": "The same coordinate pair appears in more than one row."},
    "CRS_NOT_DECLARED": {"category": "coordinate", "severity": Severity.WARNING,
                   "description": "Coordinate-like fields were found but no coordinate reference system was declared. GeoNerva does not guess a CRS."},

    # --- Drillhole domain (foundation only) ---
    "MISSING_HOLE_ID": {"category": "drillhole", "severity": Severity.ERROR,
                   "description": "A row is missing its drillhole identifier."},
    "NON_NUMERIC_INTERVAL": {"category": "drillhole", "severity": Severity.ERROR,
                   "description": "A From/To interval value is not numeric."},
    "DRILL_FROM_GREATER_THAN_TO": {"category": "drillhole", "severity": Severity.ERROR,
                   "description": "From depth is greater than To depth for an interval."},
    "OVERLAPPING_INTERVAL": {"category": "drillhole", "severity": Severity.WARNING,
                   "description": "Two intervals for the same hole overlap."},
}


def rule(code: str) -> dict:
    """Look up a rule's registered metadata. Raises if a validator
    references a rule_code that was never registered -- catches typos and
    undocumented findings at development time rather than at runtime."""
    if code not in RULES:
        raise KeyError(f"Unregistered rule_code: {code!r} -- add it to RULES in rules.py")
    return RULES[code]


def make_finding(code: str, message: str, **kwargs) -> "Finding":
    """Build a Finding using the registry's category/severity for `code`,
    so individual validators never hard-code a category/severity that could
    drift from what's registered."""
    from app.validation.types import Finding  # local import: avoid a cycle

    meta = rule(code)
    return Finding(
        severity=meta["severity"],
        category=meta["category"],
        rule_code=code,
        message=message,
        **kwargs,
    )
