"""Types for the canonical materialization engine (Sprint 3 Part 1)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ApprovedMapping:
    """One approved (mapping_reviews.decision == 'approve') schema mapping
    result -- the only kind of mapping this engine is allowed to act on."""
    schema_mapping_result_id: str
    source_field: str
    canonical_field: str  # the EFFECTIVE canonical field (human override applied if any)
    source_unit: str | None = None


@dataclass
class MaterializedSample:
    source_row_number: int
    sample_id_raw: str
    schema_mapping_result_id: str


@dataclass
class MaterializedDrillhole:
    source_row_number: int
    hole_id_raw: str
    schema_mapping_result_id: str


@dataclass
class MaterializedInterval:
    source_row_number: int
    hole_id_raw: str  # links to a MaterializedDrillhole by raw id within this run
    from_depth_raw: str
    to_depth_raw: str
    from_depth: float | None
    to_depth: float | None
    schema_mapping_result_id: str


@dataclass
class MaterializedCoordinate:
    source_row_number: int
    owner_type: str  # 'sample' | 'drillhole'
    latitude_raw: str | None
    longitude_raw: str | None
    easting_raw: str | None
    northing_raw: str | None
    crs_declared: str | None
    spatial_status: str  # 'complete' | 'crs_missing'


@dataclass
class MaterializedAssayResult:
    source_row_number: int
    canonical_field: str
    value_raw: str
    value_numeric: float | None
    unit: str | None
    is_qualified: bool
    censoring_type: str | None
    schema_mapping_result_id: str


@dataclass
class MaterializationResult:
    samples: list[MaterializedSample] = field(default_factory=list)
    drillholes: list[MaterializedDrillhole] = field(default_factory=list)
    intervals: list[MaterializedInterval] = field(default_factory=list)
    coordinates: list[MaterializedCoordinate] = field(default_factory=list)
    assay_results: list[MaterializedAssayResult] = field(default_factory=list)
    # Source fields that had an approved mapping but weren't materialized
    # for a structural reason (e.g. an assay column with no sample_id column
    # to attach to) -- distinct from fields simply not yet approved.
    skipped_fields: list[dict] = field(default_factory=list)

    @property
    def summary(self) -> dict:
        return {
            "sample_count": len(self.samples),
            "drillhole_count": len(self.drillholes),
            "interval_count": len(self.intervals),
            "coordinate_count": len(self.coordinates),
            "assay_result_count": len(self.assay_results),
            "skipped_fields": self.skipped_fields,
        }
