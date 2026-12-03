"""
Spatialization engine (Sprint 3 Part 4). Turns a canonical_coordinates row
(Part 1 -- raw latitude_raw/longitude_raw/easting_raw/northing_raw/
crs_declared strings) into a decision: can this become real geometry, and
if so, from which pair of fields?

Reuses Part 2's numeric/range validation (app.validation.data_quality_validator
.looks_numeric, app.validation.domain.coordinate's LATITUDE_RANGE/LONGITUDE_RANGE)
rather than redefining "is this a valid coordinate" a second time.

Hard rules (directive §4, §10) -- this function is the enforcement point:
- Geographic (lat/lon) and projected (easting/northing) are never combined.
- A CRS is only ever taken from an explicit, unambiguous declaration
  (app.gis.crs.parse_srid) -- never inferred from context, never defaulted.
- If both pairs are present in the same row, that's ambiguous, not a
  "prefer one" case -- flagged, not resolved by guessing.
"""
from __future__ import annotations

from app.gis.crs import parse_srid
from app.gis.types import SpatializationResult
from app.validation.data_quality_validator import looks_numeric
from app.validation.domain.coordinate import LATITUDE_RANGE, LONGITUDE_RANGE


def _present(raw: str | None) -> bool:
    return raw is not None and raw.strip() != ""


def spatialize_coordinate(
    *,
    latitude_raw: str | None,
    longitude_raw: str | None,
    easting_raw: str | None,
    northing_raw: str | None,
    crs_declared: str | None,
) -> SpatializationResult:
    has_geographic = _present(latitude_raw) and _present(longitude_raw)
    has_projected = _present(easting_raw) and _present(northing_raw)

    if has_geographic and has_projected:
        return SpatializationResult(
            status="ambiguous",
            reason="Both geographic (lat/lon) and projected (easting/northing) values are present; "
            "which pair to use cannot be decided automatically.",
        )

    if not has_geographic and not has_projected:
        return SpatializationResult(status="invalid", reason="No complete coordinate pair present.")

    srid = parse_srid(crs_declared)
    if srid is None:
        return SpatializationResult(
            status="crs_missing",
            reason=f"No unambiguous CRS declared (crs_declared={crs_declared!r}); coordinate values are "
            "preserved but not spatialized.",
        )

    if has_geographic:
        if not (looks_numeric(latitude_raw) and looks_numeric(longitude_raw)):
            return SpatializationResult(status="invalid", reason="Latitude/longitude is not numeric.")
        lat, lon = float(latitude_raw), float(longitude_raw)
        if not (LATITUDE_RANGE[0] <= lat <= LATITUDE_RANGE[1]):
            return SpatializationResult(status="invalid", reason=f"Latitude {lat} is outside {LATITUDE_RANGE}.")
        if not (LONGITUDE_RANGE[0] <= lon <= LONGITUDE_RANGE[1]):
            return SpatializationResult(status="invalid", reason=f"Longitude {lon} is outside {LONGITUDE_RANGE}.")
        return SpatializationResult(
            status="complete", srid=srid, longitude_or_easting=lon, latitude_or_northing=lat,
            coordinate_basis="geographic",
        )

    # Projected: no universal numeric range check applies (valid
    # easting/northing ranges are CRS-specific) -- numeric-ness is the only
    # thing checkable without knowing the specific projection's bounds,
    # which this function deliberately does not look up or assume.
    if not (looks_numeric(easting_raw) and looks_numeric(northing_raw)):
        return SpatializationResult(status="invalid", reason="Easting/northing is not numeric.")
    return SpatializationResult(
        status="complete", srid=srid, longitude_or_easting=float(easting_raw), latitude_or_northing=float(northing_raw),
        coordinate_basis="projected",
    )
