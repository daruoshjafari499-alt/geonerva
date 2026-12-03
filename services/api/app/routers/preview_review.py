"""
Sprint 2 / Part 4 -- Data Preview & Human Review API.

Same authorization pattern as every other router (ADR-0010): the caller's
own Supabase session does all the enforcement. This router's job is only to
assemble the preview (joining validation profile sample values + mapping
results + review history) and to record review EVENTS -- it never mutates
schema_mapping_results (directive: "Human Review فقط باید Decision/Event
ثبت کند").
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from supabase import Client
from typing import Literal

from app.core.supabase_client import get_request_client
from app.mapping.canonical_schema import CANONICAL_FIELDS
from app.review.status import ReviewEvent, compute_effective_state

router = APIRouter(prefix="/api/v1/projects/{project_id}", tags=["preview", "review"])


class ReviewRequest(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str | None = None
    # Human Override (directive §16-17): only meaningful with decision="approve".
    # Must be a registered canonical field -- validated below, never trusted
    # as free text that could reference a field the engine doesn't know about.
    canonical_field_override: str | None = None


def _reviews_from_rows(rows: list[dict]) -> list[ReviewEvent]:
    return [
        ReviewEvent(
            id=r["id"], decision=r["decision"], reviewer_id=r.get("reviewer_id"),
            canonical_field_override=r.get("canonical_field_override"),
            reason=r.get("reason"), created_at=r["created_at"],
        )
        for r in rows
    ]


@router.get("/schema-mapping-runs/{run_id}/preview")
def get_mapping_preview(project_id: str, run_id: str, client: Client = Depends(get_request_client)):
    run_res = client.table("schema_mapping_runs").select("*").eq("id", run_id).eq("project_id", project_id).single().execute()
    if not run_res.data:
        raise HTTPException(status_code=404, detail="Schema mapping run not found or not accessible")
    run = run_res.data

    results_res = (
        client.table("schema_mapping_results")
        .select("*")
        .eq("schema_mapping_run_id", run_id)
        .eq("project_id", project_id)
        .execute()
    )
    results = results_res.data or []

    # Sample values come from the SAME validation profile Part 3 already read
    # column names from -- reused, not re-fetched/re-parsed from the source
    # file (directive §2 for Part 3 still applies: don't bypass Validation).
    sample_values_by_column: dict[str, list] = {}
    if run.get("validation_run_id"):
        vr = client.table("validation_runs").select("summary").eq("id", run["validation_run_id"]).single().execute()
        profile = (vr.data or {}).get("summary", {}).get("profile")
        if profile:
            for col in profile.get("columns", []):
                sample_values_by_column[col["name"]] = col.get("sample_values", [])

    result_ids = [r["id"] for r in results]
    reviews_by_result: dict[str, list[dict]] = {rid: [] for rid in result_ids}
    if result_ids:
        reviews_res = (
            client.table("mapping_reviews")
            .select("*")
            .in_("schema_mapping_result_id", result_ids)
            .eq("project_id", project_id)
            .execute()
        )
        for row in reviews_res.data or []:
            reviews_by_result.setdefault(row["schema_mapping_result_id"], []).append(row)

    preview_rows = []
    for r in results:
        events = _reviews_from_rows(reviews_by_result.get(r["id"], []))
        state = compute_effective_state(original_canonical_field=r["canonical_field"], reviews=events)
        preview_rows.append({
            "schema_mapping_result_id": r["id"],
            "source_field": r["source_field"],
            "sample_values": sample_values_by_column.get(r["source_field"], []),
            "canonical_field": r["canonical_field"],  # engine's original suggestion, always
            "effective_canonical_field": state.effective_canonical_field,
            "confidence": r["confidence"],
            "source_unit": r["source_unit"],
            "mapping_method": r["mapping_method"],
            "reason": r["reason"],
            "status": state.status,  # 'pending' | 'approved' | 'rejected'
            "review_count": state.review_count,
            "latest_review": (
                {
                    "decision": state.latest_review.decision,
                    "reviewer_id": state.latest_review.reviewer_id,
                    "reason": state.latest_review.reason,
                    "created_at": state.latest_review.created_at,
                }
                if state.latest_review
                else None
            ),
        })

    return {"schema_mapping_run_id": run_id, "fields": preview_rows}


@router.post("/schema-mapping-results/{result_id}/review")
def review_mapping_result(
    project_id: str, result_id: str, body: ReviewRequest, client: Client = Depends(get_request_client)
):
    if body.canonical_field_override is not None:
        if body.decision != "approve":
            raise HTTPException(status_code=400, detail="canonical_field_override is only valid with decision='approve'")
        if body.canonical_field_override not in CANONICAL_FIELDS:
            raise HTTPException(
                status_code=400,
                detail=f"'{body.canonical_field_override}' is not a registered canonical field",
            )

    # Insert-only. RLS (mapping_reviews_insert policy) + the
    # validate_mapping_review_target trigger (0008) are what actually decide
    # whether this succeeds -- viewer role, wrong project, or a
    # nonexistent/foreign result_id all fail here, not in this function.
    row = {
        "schema_mapping_result_id": result_id,
        "project_id": project_id,
        "decision": body.decision,
        "reason": body.reason,
        "canonical_field_override": body.canonical_field_override,
    }
    try:
        inserted = client.table("mapping_reviews").insert(row).execute()
    except Exception as exc:
        # Supabase surfaces RLS/trigger rejections as HTTP errors from
        # postgrest-py; we don't try to distinguish "wrong role" from
        # "result doesn't exist" here -- both are legitimately 403-shaped
        # from the caller's point of view (they can't tell which without
        # already having access they don't have).
        raise HTTPException(status_code=403, detail=f"Review not permitted: {exc}") from exc

    if not inserted.data:
        raise HTTPException(status_code=403, detail="Review not permitted (no row returned)")
    return inserted.data[0]
