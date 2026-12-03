"""Canonical materialization API; reuses the existing pure materialization engine."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from supabase import Client

from app.canonical.engine import materialize
from app.canonical.types import ApprovedMapping
from app.core.supabase_client import get_request_client
from app.core.supabase_errors import execute_or_http
from app.review.status import ReviewEvent, compute_effective_state
from app.validation.structural_validator import parse_tabular_file

router = APIRouter(prefix="/api/v1/projects/{project_id}", tags=["canonical", "materialization"])


def _extension(file_name: str | None, fmt: str | None) -> str:
    if file_name and "." in file_name:
        return file_name.rsplit(".", 1)[-1].lower()
    return (fmt or "").lower()


def _one(data):
    return data[0] if isinstance(data, list) and data else data


def _latest(client: Client, table: str, project_id: str, dataset_id: str, *, status: str | None = None):
    query = client.table(table).select("*").eq("project_id", project_id).eq("dataset_id", dataset_id)
    if status:
        query = query.eq("status", status)
    query = query.order("created_at", desc=True).limit(1)
    return _one(execute_or_http(query, operation=f"get latest {table}").data)


def _approved_mappings(client: Client, project_id: str, mapping_run_id: str) -> tuple[list[ApprovedMapping], list[dict]]:
    results = execute_or_http(
        client.table("schema_mapping_results").select("*").eq("project_id", project_id).eq("schema_mapping_run_id", mapping_run_id),
        operation="get schema mapping results",
    ).data or []
    ids = [str(row["id"]) for row in results]
    review_rows = []
    if ids:
        review_rows = execute_or_http(
            client.table("mapping_reviews").select("*").in_("schema_mapping_result_id", ids).eq("project_id", project_id),
            operation="get schema mapping reviews",
        ).data or []
    by_result: dict[str, list[ReviewEvent]] = {result_id: [] for result_id in ids}
    for row in review_rows:
        by_result.setdefault(str(row["schema_mapping_result_id"]), []).append(
            ReviewEvent(
                id=str(row["id"]), decision=row["decision"], reviewer_id=row.get("reviewer_id"),
                canonical_field_override=row.get("canonical_field_override"), reason=row.get("reason"),
                created_at=row["created_at"],
            )
        )

    approved: list[ApprovedMapping] = []
    states: list[dict] = []
    for row in results:
        state = compute_effective_state(original_canonical_field=row.get("canonical_field"), reviews=by_result.get(str(row["id"]), []))
        states.append({"id": str(row["id"]), "source_field": row["source_field"], "status": state.status, "effective_canonical_field": state.effective_canonical_field})
        if state.status == "approved" and state.effective_canonical_field:
            approved.append(
                ApprovedMapping(
                    schema_mapping_result_id=str(row["id"]), source_field=row["source_field"],
                    canonical_field=state.effective_canonical_field, source_unit=row.get("source_unit"),
                )
            )
    return approved, states


def _update_run(client: Client, project_id: str, run_id: str, status: str, *, summary: dict | None = None):
    payload = {"status": status, "completed_at": datetime.now(timezone.utc).isoformat()}
    if summary is not None:
        payload["summary"] = summary
    execute_or_http(
        client.table("canonical_materialization_runs").update(payload).eq("id", run_id).eq("project_id", project_id),
        operation="update canonical materialization run",
    )


def _insert(client: Client, table: str, row: dict, *, operation: str):
    result = execute_or_http(client.table(table).insert(row), operation=operation)
    if not result.data:
        raise HTTPException(status_code=502, detail=f"{operation} returned no record")


@router.get("/datasets/{dataset_id}/status")
def dataset_status(project_id: str, dataset_id: str, client: Client = Depends(get_request_client)):
    dataset = _one(execute_or_http(client.table("datasets").select("id,project_id,file_name,name,format,dataset_type").eq("id", dataset_id).eq("project_id", project_id).limit(1), operation="get dataset status").data)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found or not accessible")
    validation = _latest(client, "validation_runs", project_id, dataset_id)
    mapping = _latest(client, "schema_mapping_runs", project_id, dataset_id)
    materialization = _latest(client, "canonical_materialization_runs", project_id, dataset_id)
    return {"dataset": dataset, "stages": {"upload": "registered", "validation": validation, "mapping": mapping, "materialization": materialization}}


@router.post("/datasets/{dataset_id}/materialize")
def materialize_dataset(project_id: str, dataset_id: str, client: Client = Depends(get_request_client)):
    dataset = _one(execute_or_http(client.table("datasets").select("id,storage_path,file_name,name,format,file_size").eq("id", dataset_id).eq("project_id", project_id).limit(1), operation="get dataset for materialization").data)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found or not accessible")

    existing = _latest(client, "canonical_materialization_runs", project_id, dataset_id, status="completed")
    if existing is not None:
        return {"materialization_run": existing, "idempotent": True}

    mapping_run = _latest(client, "schema_mapping_runs", project_id, dataset_id)
    if mapping_run is None:
        raise HTTPException(status_code=409, detail="Run schema mapping and review mappings before materialization")

    approved, mapping_states = _approved_mappings(client, project_id, str(mapping_run["id"]))
    if not approved:
        raise HTTPException(status_code=409, detail="No approved mapping is available for materialization")

    run_id = str(uuid4())
    now = datetime.now(timezone.utc).isoformat()
    _insert(client, "canonical_materialization_runs", {
        "id": run_id, "project_id": project_id, "dataset_id": dataset_id,
        "schema_mapping_run_id": mapping_run["id"], "status": "running",
        "started_at": now, "created_at": now, "summary": {},
    }, operation="create canonical materialization run")

    try:
        try:
            content = client.storage.from_("project-files").download(dataset["storage_path"])
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Could not download source dataset: {exc}") from exc
        extension = _extension(dataset.get("file_name"), dataset.get("format"))
        if extension not in {"csv", "xlsx", "xls"}:
            raise HTTPException(status_code=422, detail="Materialization currently supports validated CSV/XLSX/XLS datasets only")
        frame = parse_tabular_file(content, extension)
        rows = [{str(key): str(value) for key, value in row.items()} for row in frame.to_dict(orient="records")]
        result = materialize(rows, approved)
        if not result.samples and not result.drillholes and not result.assay_results and not result.coordinates and not result.intervals:
            raise HTTPException(status_code=422, detail="Approved mappings produced no materializable canonical records")

        sample_ids_by_row: dict[int, str] = {}
        for item in result.samples:
            entity_id = str(uuid4())
            sample_ids_by_row[item.source_row_number] = entity_id
            _insert(client, "canonical_samples", {
                "id": entity_id, "project_id": project_id, "dataset_id": dataset_id,
                "schema_mapping_result_id": item.schema_mapping_result_id, "canonical_materialization_run_id": run_id,
                "source_row_number": item.source_row_number, "sample_id_raw": item.sample_id_raw,
            }, operation="persist canonical sample")

        drillhole_ids_by_raw: dict[str, str] = {}
        for item in result.drillholes:
            if item.hole_id_raw in drillhole_ids_by_raw:
                continue
            entity_id = str(uuid4())
            drillhole_ids_by_raw[item.hole_id_raw] = entity_id
            _insert(client, "canonical_drillholes", {
                "id": entity_id, "project_id": project_id, "dataset_id": dataset_id,
                "schema_mapping_result_id": item.schema_mapping_result_id, "canonical_materialization_run_id": run_id,
                "source_row_number": item.source_row_number, "hole_id_raw": item.hole_id_raw,
            }, operation="persist canonical drillhole")

        for item in result.intervals:
            drillhole_id = drillhole_ids_by_raw.get(item.hole_id_raw)
            if drillhole_id is None:
                continue
            _insert(client, "canonical_drillhole_intervals", {
                "id": str(uuid4()), "project_id": project_id, "canonical_drillhole_id": drillhole_id,
                "dataset_id": dataset_id, "schema_mapping_result_id": item.schema_mapping_result_id,
                "canonical_materialization_run_id": run_id, "source_row_number": item.source_row_number,
                "from_depth_raw": item.from_depth_raw, "to_depth_raw": item.to_depth_raw,
                "from_depth": item.from_depth, "to_depth": item.to_depth,
            }, operation="persist canonical interval")

        for item in result.coordinates:
            owner_id = drillhole_ids_by_raw.get(rows[item.source_row_number - 1].get(next((m.source_field for m in approved if m.canonical_field == "drillhole.hole_id"), ""), "")) if item.owner_type == "drillhole" else sample_ids_by_row.get(item.source_row_number)
            if owner_id is None:
                continue
            _insert(client, "canonical_coordinates", {
                "id": str(uuid4()), "project_id": project_id, "owner_type": item.owner_type, "owner_id": owner_id,
                "dataset_id": dataset_id, "canonical_materialization_run_id": run_id,
                "source_row_number": item.source_row_number, "latitude_raw": item.latitude_raw,
                "longitude_raw": item.longitude_raw, "easting_raw": item.easting_raw, "northing_raw": item.northing_raw,
                "crs_declared": item.crs_declared, "spatial_status": item.spatial_status,
            }, operation="persist canonical coordinate")

        for item in result.assay_results:
            sample_id = sample_ids_by_row.get(item.source_row_number)
            if sample_id is None:
                continue
            _insert(client, "canonical_assay_results", {
                "id": str(uuid4()), "project_id": project_id, "canonical_sample_id": sample_id,
                "dataset_id": dataset_id, "schema_mapping_result_id": item.schema_mapping_result_id,
                "canonical_materialization_run_id": run_id, "source_row_number": item.source_row_number,
                "canonical_field": item.canonical_field, "value_raw": item.value_raw,
                "value_numeric": item.value_numeric, "unit": item.unit, "is_qualified": item.is_qualified,
                "censoring_type": item.censoring_type,
            }, operation="persist canonical assay result")

        summary = {**result.summary, "mapping_states": mapping_states, "synthetic": False}
        _update_run(client, project_id, run_id, "completed", summary=summary)
        return {"materialization_run_id": run_id, "status": "completed", "summary": summary, "idempotent": False}
    except HTTPException:
        try:
            _update_run(client, project_id, run_id, "failed", summary={"mapping_states": mapping_states})
        except Exception:
            pass
        raise
    except Exception as exc:
        try:
            _update_run(client, project_id, run_id, "failed", summary={"mapping_states": mapping_states})
        except Exception:
            pass
        raise HTTPException(status_code=502, detail="Canonical materialization failed; source data was not modified") from exc
