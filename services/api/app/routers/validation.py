"""
Sprint 2 / Part 2 -- Data Validation Engine API.

Same authorization pattern as ingestion.py (ADR-0010): every query goes
through the caller's own Supabase session, so RLS -- not this file --
decides who can trigger a validation run or read its results. This router
adds only what RLS can't: downloading the file, running the engine, and
shaping the response.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from supabase import Client

from app.core.supabase_client import get_request_client
from app.validation.engine import run_dataset_validation
from app.validation.types import ValidationRunResult

router = APIRouter(prefix="/api/v1/projects/{project_id}", tags=["validation"])


def _extension_of(file_name: str | None, fmt: str | None) -> str:
    if file_name and "." in file_name:
        return file_name.rsplit(".", 1)[-1].lower()
    return (fmt or "").lower()


def _persist_run(client: Client, project_id: str, dataset_id: str, result: ValidationRunResult) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    run_row = {
        "project_id": project_id,
        "dataset_id": dataset_id,
        "validation_type": result.validation_type,
        "status": result.status,
        "started_at": now,
        "completed_at": now,
        "summary": {**result.summary, **({"profile": result.profile} if result.profile else {})},
    }
    inserted = client.table("validation_runs").insert(run_row).execute()
    if not inserted.data:
        raise HTTPException(status_code=500, detail="Failed to record validation run")
    run_id = inserted.data[0]["id"]

    if result.findings:
        rows = [
            {
                "project_id": project_id,
                "validation_run_id": run_id,
                "severity": f.severity.value,
                "category": f.category,
                "rule_code": f.rule_code,
                "message": f.message,
                "field_name": f.field_name,
                "row_number": f.row_number,
                "value_reference": f.value_reference,
                "metadata": f.metadata,
            }
            for f in result.findings
        ]
        client.table("validation_results").insert(rows).execute()

    return inserted.data[0]


@router.post("/datasets/{dataset_id}/validate")
def validate_dataset(project_id: str, dataset_id: str, client: Client = Depends(get_request_client)):
    dataset_res = (
        client.table("datasets")
        .select("id, storage_path, format, file_name, file_size")
        .eq("id", dataset_id)
        .eq("project_id", project_id)
        .single()
        .execute()
    )
    if not dataset_res.data:
        raise HTTPException(status_code=404, detail="Dataset not found or not accessible")
    dataset = dataset_res.data

    try:
        content = client.storage.from_("project-files").download(dataset["storage_path"])
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not download file from storage: {exc}") from exc

    extension = _extension_of(dataset.get("file_name"), dataset.get("format"))
    file_size = dataset.get("file_size") or len(content)

    result = run_dataset_validation(content=content, extension=extension, file_size=file_size)
    run_row = _persist_run(client, project_id, dataset_id, result)

    return {
        "validation_run_id": run_row["id"],
        "status": result.status,
        "summary": result.summary,
        "finding_count": len(result.findings),
    }


@router.get("/validation-runs/{run_id}")
def get_validation_run(project_id: str, run_id: str, client: Client = Depends(get_request_client)):
    res = client.table("validation_runs").select("*").eq("id", run_id).eq("project_id", project_id).single().execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Validation run not found or not accessible")
    return res.data


@router.get("/validation-runs/{run_id}/results")
def get_validation_results(project_id: str, run_id: str, client: Client = Depends(get_request_client)):
    res = (
        client.table("validation_results")
        .select("*")
        .eq("validation_run_id", run_id)
        .eq("project_id", project_id)
        .execute()
    )
    return res.data


@router.get("/datasets/{dataset_id}/profile")
def get_dataset_profile(project_id: str, dataset_id: str, client: Client = Depends(get_request_client)):
    res = (
        client.table("validation_runs")
        .select("id, summary, completed_at")
        .eq("project_id", project_id)
        .eq("dataset_id", dataset_id)
        .order("completed_at", desc=True)
        .limit(1)
        .execute()
    )
    if not res.data or "profile" not in (res.data[0].get("summary") or {}):
        raise HTTPException(status_code=404, detail="No profile available yet -- run validation first")
    return res.data[0]["summary"]["profile"]
