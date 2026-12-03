"""
Canonical Materialization Engine (Sprint 3 Part 1).

Reads rows from an already-ingested, already-validated source file and a
list of human-APPROVED schema mappings only, and produces canonical
entities. Nothing here touches the source file or any prior-stage record --
this is a pure, read-in/build-new-objects-out function; the caller
(app/routers/canonical.py, not built in this pass) is responsible for
persisting the results and for filtering mappings down to 'approved' via
app.review.status.compute_effective_state BEFORE calling this engine. A
mapping that is merely 'suggested'/'pending' must never reach here.
"""
from __future__ import annotations

from app.canonical.censoring import classify_censoring_type
from app.canonical.types import (
    ApprovedMapping,
    MaterializationResult,
    MaterializedAssayResult,
    MaterializedCoordinate,
    MaterializedDrillhole,
    MaterializedInterval,
    MaterializedSample,
)
from app.validation.data_quality_validator import looks_numeric
from app.validation.domain.coordinate import CRS_DECLARATION_NAMES
from app.mapping.normalize import normalize_column_name


def _find_crs_column(fieldnames: list[str]) -> str | None:
    for name in fieldnames:
        if normalize_column_name(name) in CRS_DECLARATION_NAMES:
            return name
    return None


def materialize(rows: list[dict[str, str]], approved_mappings: list[ApprovedMapping]) -> MaterializationResult:
    by_canonical: dict[str, ApprovedMapping] = {}
    assay_mappings: list[ApprovedMapping] = []
    for m in approved_mappings:
        if m.canonical_field.startswith("assay."):
            assay_mappings.append(m)
        else:
            by_canonical[m.canonical_field] = m

    sample_mapping = by_canonical.get("sample_id")
    hole_mapping = by_canonical.get("drillhole.hole_id")
    from_mapping = by_canonical.get("drillhole.from")
    to_mapping = by_canonical.get("drillhole.to")
    lat_mapping = by_canonical.get("coordinate.latitude")
    lon_mapping = by_canonical.get("coordinate.longitude")
    easting_mapping = by_canonical.get("coordinate.easting")
    northing_mapping = by_canonical.get("coordinate.northing")

    result = MaterializationResult()

    if assay_mappings and sample_mapping is None:
        result.skipped_fields.append({
            "source_fields": [m.source_field for m in assay_mappings],
            "reason": "Assay value column(s) approved, but no approved sample_id column exists to attach results to.",
        })
        assay_mappings = []

    crs_field = _find_crs_column(list(rows[0].keys())) if rows else None

    seen_hole_ids: set[str] = set()

    for row_number, row in enumerate(rows, start=1):
        sample_id_raw = row.get(sample_mapping.source_field, "").strip() if sample_mapping else ""
        hole_id_raw = row.get(hole_mapping.source_field, "").strip() if hole_mapping else ""

        if sample_mapping and sample_id_raw:
            result.samples.append(MaterializedSample(
                source_row_number=row_number, sample_id_raw=sample_id_raw,
                schema_mapping_result_id=sample_mapping.schema_mapping_result_id,
            ))

        if hole_mapping and hole_id_raw and hole_id_raw not in seen_hole_ids:
            seen_hole_ids.add(hole_id_raw)
            result.drillholes.append(MaterializedDrillhole(
                source_row_number=row_number, hole_id_raw=hole_id_raw,
                schema_mapping_result_id=hole_mapping.schema_mapping_result_id,
            ))

        if hole_mapping and hole_id_raw and from_mapping and to_mapping:
            from_raw = row.get(from_mapping.source_field, "").strip()
            to_raw = row.get(to_mapping.source_field, "").strip()
            if from_raw and to_raw:
                result.intervals.append(MaterializedInterval(
                    source_row_number=row_number, hole_id_raw=hole_id_raw,
                    from_depth_raw=from_raw, to_depth_raw=to_raw,
                    from_depth=float(from_raw) if looks_numeric(from_raw) else None,
                    to_depth=float(to_raw) if looks_numeric(to_raw) else None,
                    schema_mapping_result_id=from_mapping.schema_mapping_result_id,
                ))

        coord_fields = [lat_mapping, lon_mapping, easting_mapping, northing_mapping]
        if any(coord_fields):
            def _raw(m):
                return row.get(m.source_field, "").strip() if m else None

            lat_raw, lon_raw, east_raw, north_raw = (_raw(lat_mapping), _raw(lon_mapping), _raw(easting_mapping), _raw(northing_mapping))
            if any([lat_raw, lon_raw, east_raw, north_raw]):
                owner_type = "drillhole" if (hole_mapping and hole_id_raw) else "sample"
                crs_value = row.get(crs_field, "").strip() if crs_field else None
                result.coordinates.append(MaterializedCoordinate(
                    source_row_number=row_number, owner_type=owner_type,
                    latitude_raw=lat_raw, longitude_raw=lon_raw, easting_raw=east_raw, northing_raw=north_raw,
                    crs_declared=crs_value or None,
                    spatial_status="complete" if crs_value else "crs_missing",
                ))

        if sample_mapping and sample_id_raw:
            for am in assay_mappings:
                value_raw = row.get(am.source_field, "")
                if value_raw.strip() == "":
                    continue  # an empty assay cell materializes nothing -- not a fabricated zero
                censoring_type = classify_censoring_type(value_raw)
                is_qualified = censoring_type is not None
                value_numeric = None
                if not is_qualified and looks_numeric(value_raw.strip()):
                    value_numeric = float(value_raw.strip())
                result.assay_results.append(MaterializedAssayResult(
                    source_row_number=row_number, canonical_field=am.canonical_field,
                    value_raw=value_raw, value_numeric=value_numeric, unit=am.source_unit,
                    is_qualified=is_qualified, censoring_type=censoring_type,
                    schema_mapping_result_id=am.schema_mapping_result_id,
                ))

    return result
