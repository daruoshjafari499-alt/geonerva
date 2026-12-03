"""
Sprint 2 / Part 3 -- Data Normalization & Schema Mapping API.

Same authorization pattern as ingestion.py/validation.py (ADR-0010): every
query goes through the caller's own Supabase session. Confirm/reject/
needs_review are plain UPDATEs on schema_mapping_results -- RLS (plus the
identity-protection trigger in 0007) is what actually enforces that only
editor/owner can do this and that only status/reviewed_* fields change.
"""
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from supabase import Client

from app.core.supabase_client import get_request_client
from app.mapping.engine import suggest_mappings

router = APIRouter(prefix="/api/v1/projects/{project_id}", tags=["mapping"])


class ReviewRequest(BaseModel):
    status: Literal["confirmed", "rejected", "needs_review"]


@router.post("/datasets/{dataset_id}/map")
def run_schema_mapping(project_id: str, dataset_id: str, client: Client = Depends(get_request_client)):
    # Read the dataset's most recent validation profile for its column
    # names -- schema mapping deliberately does NOT re-download and re-parse
    # the file (directive §2: don't bypass Validation, and don't duplicate
    # the ingestion/validation systems). If no profile exists yet, the
    # dataset hasn't been validated -- mapping requires that step first.
    validation_res = (
        client.table("validation_runs")
        .select("id, summary")
        .eq("project_id", project_id)
        .eq("dataset_id", dataset_id)
        .order("completed_at", desc=True)
        .limit(1)
        .execute()
    )
    if not validation_res.data or "profile" not in (validation_res.data[0].get("summary") or {}):
        raise HTTPException(
            status_code=409,
            detail="No dataset profile available -- run validation (POST .../validate) before schema mapping",
        )
    validation_run = validation_res.data[0]
    columns = [c["name"] for c in validation_run["summary"]["profile"]["columns"]]

    suggestions = suggest_mappings(columns)
    now = datetime.now(timezone.utc).isoformat()

    run_row = {
        "project_id": project_id,
        "dataset_id": dataset_id,
        "validation_run_id": validation_run["id"],
        "status": "completed",
        "started_at": now,
        "completed_at": now,
        "summary": {"field_count": len(suggestions)},
    }
    inserted = client.table("schema_mapping_runs").insert(run_row).execute()
    if not inserted.data:
        raise HTTPException(status_code=500, detail="Failed to record schema mapping run")
    run_id = inserted.data[0]["id"]

    rows = [
        {
            "project_id": project_id,
            "schema_mapping_run_id": run_id,
            "source_field": s.source_field,
            "canonical_field": s.canonical_field,
            "semantic_category": s.semantic_category,
            "source_type": s.source_type,
            "canonical_type": s.canonical_type,
            "source_unit": s.source_unit,
            "canonical_unit": s.canonical_unit,
            "mapping_method": s.mapping_method,
            "confidence": s.confidence,
            "status": "needs_review" if s.canonical_field is None else "suggested",
            "reason": s.reason,
            "metadata": s.metadata,
        }
        for s in suggestions
    ]
    client.table("schema_mapping_results").insert(rows).execute()

    return {
        "schema_mapping_run_id": run_id,
        "field_count": len(suggestions),
        "suggested": sum(1 for r in rows if r["status"] == "suggested"),
        "needs_review": sum(1 for r in rows if r["status"] == "needs_review"),
    }


@router.get("/schema-mapping-runs/{run_id}")
def get_mapping_run(project_id: str, run_id: str, client: Client = Depends(get_request_client)):
    res = client.table("schema_mapping_runs").select("*").eq("id", run_id).eq("project_id", project_id).single().execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Schema mapping run not found or not accessible")
    return res.data


@router.get("/schema-mapping-runs/{run_id}/results")
def get_mapping_results(project_id: str, run_id: str, client: Client = Depends(get_request_client)):
    res = (
        client.table("schema_mapping_results")
        .select("*")
        .eq("schema_mapping_run_id", run_id)
        .eq("project_id", project_id)
        .execute()
    )
    return res.data


@router.patch("/schema-mapping-results/{result_id}")
def review_mapping_result(project_id: str, result_id: str, body: ReviewRequest, client: Client = Depends(get_request_client)):
    """Superseded by POST .../schema-mapping-results/{id}/review (Sprint 2
    Part 4, app/routers/preview_review.py), which records an append-only
    mapping_reviews EVENT instead of mutating this row directly. Left in
    place for backward compatibility (minimal-change principle) but the web
    UI uses the Part 4 endpoint exclusively -- see ADR-0015 for why a direct
    status mutation here is no longer the audit-preferred path.
    """
    # Viewer vs editor/owner is decided entirely by RLS (schema_mapping_results_update
    # policy, 0007) -- if the caller isn't allowed to write, Supabase returns
    # zero updated rows (RLS-filtered UPDATE, not an exception -- same
    # behavior documented in ADR-0008), which we surface as 403 here since
    # from the API's perspective that's what it means.
    res = (
        client.table("schema_mapping_results")
        .update({"status": body.status, "reviewed_at": datetime.now(timezone.utc).isoformat()})
        .eq("id", result_id)
        .eq("project_id", project_id)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=403, detail="Not permitted to review this mapping result (viewer role, or not found)")
    return res.data[0]
