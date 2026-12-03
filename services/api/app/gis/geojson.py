"""
GeoJSON conversion (Sprint 3 Part 4 directive §13). Pure, DB-free --
converts an already-decided SpatializationResult (status='complete' only)
into a GeoJSON Point Feature. Never called for a non-'complete' result; the
caller is expected to check status first (mirrors the DB's own
`spatial_status <> 'complete' or geometry is not null` CHECK).
"""
from __future__ import annotations

from app.gis.types import SpatializationResult


class NotSpatializedError(ValueError):
    pass


def point_to_geojson_feature(result: SpatializationResult, properties: dict | None = None) -> dict:
    if result.status != "complete":
        raise NotSpatializedError(
            f"Cannot build a GeoJSON feature from a non-complete spatialization (status={result.status!r})"
        )
    return {
        "type": "Feature",
        "geometry": {
            "type": "Point",
            "coordinates": [result.longitude_or_easting, result.latitude_or_northing],
        },
        "properties": {**(properties or {}), "srid": result.srid, "coordinate_basis": result.coordinate_basis},
    }


def feature_collection(features: list[dict]) -> dict:
    return {"type": "FeatureCollection", "features": features}
