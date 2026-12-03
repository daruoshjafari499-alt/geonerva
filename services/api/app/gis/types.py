"""Types for Sprint 3 Part 4 -- GIS Project Intelligence Foundation."""
from __future__ import annotations

from dataclasses import dataclass

SPATIAL_STATUSES = {"complete", "crs_missing", "ambiguous", "invalid"}
COORDINATE_BASES = {"geographic", "projected"}

# Mirrors canonical_spatial_objects_object_type_check in
# 0012_gis_project_intelligence_foundation.sql exactly -- kept as an
# explicit set (not derived) so extending the taxonomy is a deliberate,
# visible change in both places together, same convention as every other
# taxonomy in this project.
SPATIAL_OBJECT_TYPES = {
    "exploration_area", "license_boundary", "permit_boundary", "geological_unit",
    "geological_contact", "fault", "fracture", "alteration_zone", "mineralized_zone",
    "sample_location", "drillhole_collar", "infrastructure", "road", "drainage",
    "target_area", "observation", "project_boundary", "tenement", "other",
}


@dataclass(frozen=True)
class SpatializationResult:
    status: str  # 'complete' | 'crs_missing' | 'ambiguous' | 'invalid'
    srid: int | None = None
    longitude_or_easting: float | None = None
    latitude_or_northing: float | None = None
    coordinate_basis: str | None = None  # 'geographic' | 'projected'
    reason: str | None = None  # populated whenever status != 'complete'
