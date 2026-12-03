"""Coordinate validator (Sprint 2 Part 2 directive §8). Basic technical
checks only -- never transforms a coordinate system and never guesses an
EPSG code. If no CRS is declared, that is flagged (CRS_NOT_DECLARED) and left
for the user to resolve.
"""
from __future__ import annotations

import pandas as pd

from app.validation.data_quality_validator import looks_numeric
from app.validation.rules import make_finding
from app.validation.types import Finding

LATITUDE_NAMES = {"latitude", "lat", "y"}
LONGITUDE_NAMES = {"longitude", "long", "lon", "lng", "x"}
NORTHING_NAMES = {"northing"}
EASTING_NAMES = {"easting"}
CRS_DECLARATION_NAMES = {"crs", "epsg", "coordinate_system", "coordinate system"}

# Valid ranges, exported for reuse (Sprint 3 Part 4's spatialization logic
# needs the same bounds -- see app/gis/spatialize.py).
LATITUDE_RANGE = (-90, 90)
LONGITUDE_RANGE = (-180, 180)


def _find_column(df: pd.DataFrame, names: set[str]) -> str | None:
    for col in df.columns:
        if str(col).strip().lower() in names:
            return col
    return None


def has_coordinate_like_columns(df: pd.DataFrame) -> bool:
    cols = {str(c).strip().lower() for c in df.columns}
    return bool(cols & (LATITUDE_NAMES | LONGITUDE_NAMES | NORTHING_NAMES | EASTING_NAMES))


def validate_coordinates(df: pd.DataFrame) -> list[Finding]:
    findings: list[Finding] = []

    lat_col = _find_column(df, LATITUDE_NAMES)
    lon_col = _find_column(df, LONGITUDE_NAMES)
    easting_col = _find_column(df, EASTING_NAMES)
    northing_col = _find_column(df, NORTHING_NAMES)
    crs_col = _find_column(df, CRS_DECLARATION_NAMES)

    if not any([lat_col, lon_col, easting_col, northing_col]):
        return findings  # nothing coordinate-like present; not this validator's concern

    if crs_col is None:
        findings.append(make_finding(
            "CRS_NOT_DECLARED",
            "Coordinate-like columns were found but no CRS/EPSG column was declared. "
            "GeoNerva does not assume a coordinate reference system.",
        ))

    for label, col, low, high, rule_code in (
        ("latitude", lat_col, *LATITUDE_RANGE, "INVALID_LATITUDE"),
        ("longitude", lon_col, *LONGITUDE_RANGE, "INVALID_LONGITUDE"),
    ):
        if col is None:
            continue
        for row_number, raw in df[col].astype(str).items():
            v = raw.strip()
            if v == "":
                findings.append(make_finding(
                    "MISSING_COORDINATE", f"Row {row_number + 1} is missing {label}.",
                    field_name=str(col), row_number=int(row_number) + 1,
                ))
                continue
            if not looks_numeric(v):
                findings.append(make_finding(
                    "NON_NUMERIC_COORDINATE", f"Row {row_number + 1}, column '{col}' is not numeric.",
                    field_name=str(col), row_number=int(row_number) + 1, value_reference=v,
                ))
                continue
            num = float(v)
            if not (low <= num <= high):
                findings.append(make_finding(
                    rule_code,
                    f"Row {row_number + 1}: {label} value {num} is outside the valid range [{low}, {high}].",
                    field_name=str(col), row_number=int(row_number) + 1, value_reference=v,
                ))

    if lat_col is not None and lon_col is not None:
        pairs = list(zip(df[lat_col].astype(str), df[lon_col].astype(str)))
        seen: dict[tuple[str, str], int] = {}
        for pair in pairs:
            seen[pair] = seen.get(pair, 0) + 1
        for pair, count in seen.items():
            if count > 1 and pair != ("", ""):
                findings.append(make_finding(
                    "DUPLICATE_COORDINATE",
                    f"Coordinate pair {pair} appears {count} times.",
                    metadata={"count": count},
                ))

    return findings
