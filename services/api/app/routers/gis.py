"""
Sprint 3 / Part 4 -- GIS Project Intelligence Foundation API.

Same RLS-passthrough pattern as every other router (ADR-0010) -- no new
authorization system, no bypass of project scoping. Read endpoints return
GeoJSON (app/gis/geojson.py); the one write endpoint (spatialize) only ever
runs the deterministic engine in app/gis/spatialize.py -- it never guesses a
CRS, and a coordinate that can't be safely spatialized is reported as such,
never silently skipped or faked.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from supabase import Client

from app.core.supabase_client import get_request_client
from app.gis.geojson import feature_collection, point_to_geojson_feature
from app.gis.spatialize import spatialize_coordinate
from app.gis.types import SPATIAL_OBJECT_TYPES

router = APIRouter(prefix="/api/v1/projects/{project_id}/gis", tags=["gis"])


@router.get("/layers")
def list_layers(project_id: str, client: Client = Depends(get_request_client)):
    """Layer inventory with counts -- lets the UI render an empty state
    per-layer instead of guessing what exists (directive §11: no fake data
    for a layer with nothing in it)."""
    objects_res = client.table("canonical_spatial_objects").select("object_type").eq("project_id", project_id).execute()
    counts: dict[str, int] = {t: 0 for t in SPATIAL_OBJECT_TYPES}
    for row in objects_res.data or []:
        counts[row["object_type"]] = counts.get(row["object_type"], 0) + 1

    samples_res = client.table("canonical_samples").select("id", count="exact").eq("project_id", project_id).execute()
    drillholes_res = client.table("canonical_drillholes").select("id", count="exact").eq("project_id", project_id).execute()

    return {
        "spatial_objects": counts,
        "samples": samples_res.count or 0,
        "drillhole_collars": drillholes_res.count or 0,
    }


def _in_bbox(geojson_geometry: dict, bbox: tuple[float, float, float, float] | None) -> bool:
    """Foundation-level bbox filter (directive §14): applied in Python
    after fetch rather than as a PostGIS ST_Intersects query, since that
    needs a dedicated RPC function not built in this pass (see Known
    Limitations). Only Point geometries are supported here -- the only
    geometry type this Part actually produces for samples/collars."""
    if bbox is None:
        return True
    if geojson_geometry.get("type") != "Point":
        return True  # non-point geometry: not filtered (rare in this Part)
    lon, lat = geojson_geometry["coordinates"]
    min_lon, min_lat, max_lon, max_lat = bbox
    return min_lon <= lon <= max_lon and min_lat <= lat <= max_lat


def _parse_bbox(bbox: str | None) -> tuple[float, float, float, float] | None:
    if bbox is None:
        return None
    parts = bbox.split(",")
    if len(parts) != 4:
        raise HTTPException(status_code=400, detail="bbox must be 'min_lon,min_lat,max_lon,max_lat'")
    try:
        return tuple(float(p) for p in parts)  # type: ignore[return-value]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="bbox values must be numeric") from exc


@router.get("/spatial-objects")
def get_spatial_objects(
    project_id: str,
    object_type: str | None = Query(default=None),
    bbox: str | None = Query(default=None, description="min_lon,min_lat,max_lon,max_lat"),
    client: Client = Depends(get_request_client),
):
    if object_type is not None and object_type not in SPATIAL_OBJECT_TYPES:
        raise HTTPException(status_code=400, detail=f"Unrecognized object_type; must be one of {sorted(SPATIAL_OBJECT_TYPES)}")
    parsed_bbox = _parse_bbox(bbox)

    query = client.table("gis_spatial_objects").select("*").eq("project_id", project_id)
    if object_type:
        query = query.eq("object_type", object_type)
    res = query.execute()

    features = []
    for row in res.data or []:
        if row.get("geometry_geojson") is None:
            continue  # crs_missing/ambiguous/invalid objects are listed via /layers counts, not mapped
        if not _in_bbox(row["geometry_geojson"], parsed_bbox):
            continue
        features.append({
            "type": "Feature",
            "geometry": row["geometry_geojson"],
            "properties": {
                "spatial_object_id": row["spatial_object_id"], "object_type": row["object_type"],
                "name": row["name"], "srid": row["srid"], "dataset_id": row["dataset_id"],
                "evidence_id": row["evidence_id"], "memory_entry_id": row["memory_entry_id"],
                "human_reason": row["human_reason"],
            },
        })
    return feature_collection(features)


@router.get("/samples")
def get_sample_locations(
    project_id: str,
    bbox: str | None = Query(default=None, description="min_lon,min_lat,max_lon,max_lat"),
    client: Client = Depends(get_request_client),
):
    """Sample points -- only samples with a 'complete' spatialized
    coordinate appear here (gis_sample_points joins through
    canonical_coordinate_geometries, which only ever holds 'complete' rows
    -- see the DB's own CHECK constraint and app/gis/spatialize.py)."""
    parsed_bbox = _parse_bbox(bbox)
    res = client.table("gis_sample_points").select("*").eq("project_id", project_id).execute()
    features = [
        {
            "type": "Feature",
            "geometry": row["geometry_geojson"],
            "properties": {
                "canonical_sample_id": row["canonical_sample_id"], "sample_id": row["sample_id_raw"],
                "srid": row["srid"], "coordinate_basis": row["coordinate_basis"],
                "dataset_id": row["dataset_id"], "schema_mapping_result_id": row["schema_mapping_result_id"],
            },
        }
        for row in (res.data or []) if _in_bbox(row["geometry_geojson"], parsed_bbox)
    ]
    return feature_collection(features)


@router.get("/drillhole-collars")
def get_drillhole_collars(
    project_id: str,
    bbox: str | None = Query(default=None, description="min_lon,min_lat,max_lon,max_lat"),
    client: Client = Depends(get_request_client),
):
    """Collar points only -- no drillhole trace/LineString exists anywhere
    in this schema yet, since no survey/deviation data has been ingested by
    any prior Sprint (directive §6: don't fabricate a trace)."""
    parsed_bbox = _parse_bbox(bbox)
    res = client.table("gis_drillhole_collars").select("*").eq("project_id", project_id).execute()
    features = [
        {
            "type": "Feature",
            "geometry": row["geometry_geojson"],
            "properties": {
                "canonical_drillhole_id": row["canonical_drillhole_id"], "hole_id": row["hole_id_raw"],
                "srid": row["srid"], "coordinate_basis": row["coordinate_basis"],
                "dataset_id": row["dataset_id"], "schema_mapping_result_id": row["schema_mapping_result_id"],
                "trace_status": "collar_only_no_survey_data",
            },
        }
        for row in (res.data or []) if _in_bbox(row["geometry_geojson"], parsed_bbox)
    ]
    return feature_collection(features)


@router.post("/coordinates/{canonical_coordinate_id}/spatialize")
def spatialize_one_coordinate(project_id: str, canonical_coordinate_id: str, client: Client = Depends(get_request_client)):
    """Runs the deterministic spatialization engine on one
    canonical_coordinates row and, if safe, inserts a
    canonical_coordinate_geometries row. Never guesses a CRS; a
    'crs_missing'/'ambiguous'/'invalid' result is reported, not silently
    dropped."""
    coord_res = (
        client.table("canonical_coordinates")
        .select("*")
        .eq("id", canonical_coordinate_id)
        .eq("project_id", project_id)
        .single()
        .execute()
    )
    if not coord_res.data:
        raise HTTPException(status_code=404, detail="Coordinate not found or not accessible")
    c = coord_res.data

    result = spatialize_coordinate(
        latitude_raw=c.get("latitude_raw"), longitude_raw=c.get("longitude_raw"),
        easting_raw=c.get("easting_raw"), northing_raw=c.get("northing_raw"),
        crs_declared=c.get("crs_declared"),
    )

    if result.status != "complete":
        return {"status": result.status, "reason": result.reason, "geometry_created": False}

    # WKT construction: ST_MakePoint(x, y) with x=longitude/easting,
    # y=latitude/northing -- standard (x,y) = (lon,lat) order, never swapped.
    wkt = f"SRID={result.srid};POINT({result.longitude_or_easting} {result.latitude_or_northing})"
    inserted = client.table("canonical_coordinate_geometries").insert({
        "project_id": project_id,
        "canonical_coordinate_id": canonical_coordinate_id,
        "geometry": wkt,
        "srid": result.srid,
        "coordinate_basis": result.coordinate_basis,
    }).execute()
    if not inserted.data:
        raise HTTPException(status_code=403, detail="Not permitted to create spatial geometry for this coordinate")

    return {"status": "complete", "geometry_created": True, "id": inserted.data[0]["id"]}


@router.get("/spatial-objects/{spatial_object_id}")
def get_spatial_object_detail(project_id: str, spatial_object_id: str, client: Client = Depends(get_request_client)):
    """Feature detail with full provenance (directive section 15): walks
    dataset_id / evidence_id / memory_entry_id, whichever are set, one
    level each -- enough for a UI to keep walking further via the existing
    dataset/evidence/memory endpoints (this stays a thin join, not a
    re-implementation of the lineage-walking already built for
    GET .../memory/{id}/lineage)."""
    res = (
        client.table("gis_spatial_objects")
        .select("*")
        .eq("spatial_object_id", spatial_object_id)
        .eq("project_id", project_id)
        .single()
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=404, detail="Spatial object not found or not accessible")
    obj = res.data

    provenance = {}
    if obj.get("dataset_id"):
        ds = client.table("datasets").select("id, name, format").eq("id", obj["dataset_id"]).single().execute()
        provenance["dataset"] = ds.data
    if obj.get("evidence_id"):
        ev = client.table("evidence").select("id, statement, strength, strength_reason").eq("id", obj["evidence_id"]).single().execute()
        provenance["evidence"] = ev.data
    if obj.get("memory_entry_id"):
        me = client.table("project_memory_entries").select("id, title, entry_type").eq("id", obj["memory_entry_id"]).single().execute()
        provenance["memory_entry"] = me.data
    if obj.get("human_reason"):
        provenance["human_created_reason"] = obj["human_reason"]

    return {**obj, "provenance": provenance}
