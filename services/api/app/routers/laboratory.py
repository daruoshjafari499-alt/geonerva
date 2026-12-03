"""Project-scoped Laboratory Workflow API.

The persistence names used here are draft names from the approved design. The
router is intentionally not runtime-verified until a separately approved
migration exists. Canonical values are always read from canonical_assay_results.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from supabase import Client

from app.core.supabase_client import get_request_client
from app.core.supabase_errors import execute_or_http
from app.laboratory.api_models import (
    ComparabilityAssessmentRequest,
    MethodContextCreateRequest,
    MethodPerformanceCreateRequest,
    ObservationCreateRequest,
    ObservationSetCreateRequest,
    ProcessTestCreateRequest,
    QAQCEvaluationRequest,
    ReadinessEvaluationRequest,
)
from app.laboratory.intelligence import assess_comparability_payload, assess_readiness_payload, evaluate_qaqc_payload

router = APIRouter(prefix="/api/v1/projects/{project_id}/laboratory", tags=["laboratory"])


def _one(data):
    return data[0] if isinstance(data, list) and data else data


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _project_row(client: Client, table: str, row_id: str, project_id: str, operation: str):
    row = _one(execute_or_http(
        client.table(table).select("*").eq("id", row_id).eq("project_id", project_id).limit(1),
        operation=operation,
    ).data)
    if row is None:
        raise HTTPException(status_code=404, detail="Record not found or not accessible")
    return row


def _insert(client: Client, table: str, row: dict, operation: str):
    result = execute_or_http(client.table(table).insert(row), operation=operation)
    if not result.data:
        raise HTTPException(status_code=502, detail=f"{operation} returned no record")
    return _one(result.data)


@router.get("/overview")
def laboratory_overview(project_id: str, client: Client = Depends(get_request_client)):
    datasets = execute_or_http(
        client.table("datasets").select("id,file_name,dataset_type,created_at").eq("project_id", project_id),
        operation="list laboratory datasets",
    ).data or []
    samples = execute_or_http(
        client.table("canonical_samples").select("id,dataset_id").eq("project_id", project_id),
        operation="list laboratory samples",
    ).data or []
    assays = execute_or_http(
        client.table("canonical_assay_results").select("id,canonical_sample_id,value_raw,value_numeric,is_qualified,censoring_type").eq("project_id", project_id),
        operation="list laboratory assay results",
    ).data or []
    sets = execute_or_http(
        client.table("scientific_observation_sets").select("id,status,dataset_id").eq("project_id", project_id),
        operation="list laboratory observation sets",
    ).data or []
    return {
        "project_id": project_id,
        "counts": {
            "laboratory_datasets": len(datasets),
            "samples": len(samples),
            "assay_results": len(assays),
            "observation_sets": len(sets),
            "qualified_or_censored_results": sum(1 for row in assays if row.get("is_qualified") or row.get("censoring_type")),
        },
        "datasets": datasets,
        "observation_sets": sets,
        "scientific_integrity": {
            "qualified_values_preserved": True,
            "failed_qaqc_does_not_delete_canonical": True,
            "method_comparability_requires_explicit_rule": True,
        },
    }


@router.get("/observation-sets")
def list_observation_sets(project_id: str, client: Client = Depends(get_request_client)):
    rows = execute_or_http(
        client.table("scientific_observation_sets").select("*").eq("project_id", project_id).order("created_at", desc=True),
        operation="list observation sets",
    ).data or []
    return {"observation_sets": rows}


@router.post("/observation-sets")
def create_observation_set(project_id: str, body: ObservationSetCreateRequest, client: Client = Depends(get_request_client)):
    dataset = _project_row(client, "datasets", body.dataset_id, project_id, "verify observation set dataset")
    run = _one(execute_or_http(
        client.table("canonical_materialization_runs").select("id,status,dataset_id").eq("id", body.canonical_materialization_run_id).eq("project_id", project_id).eq("dataset_id", body.dataset_id).limit(1),
        operation="verify observation set materialization",
    ).data)
    if run is None or run.get("status") != "completed":
        raise HTTPException(status_code=409, detail="Observation Set requires a completed Canonical materialization run")
    return _insert(client, "scientific_observation_sets", {
        "id": str(uuid4()), "project_id": project_id, "dataset_id": dataset["id"],
        "canonical_materialization_run_id": run["id"], "set_kind": body.set_kind.model_dump(),
        "status": "draft", "default_method_context_id": body.default_method_context_id,
        "version": 1, "source_reference": body.source_reference, "synthetic": body.synthetic,
        "created_at": _now(),
    }, "create observation set")


@router.get("/observation-sets/{observation_set_id}")
def get_observation_set(project_id: str, observation_set_id: str, client: Client = Depends(get_request_client)):
    observation_set = _project_row(client, "scientific_observation_sets", observation_set_id, project_id, "get observation set")
    observations = execute_or_http(
        client.table("scientific_laboratory_observations").select("*").eq("project_id", project_id).eq("observation_set_id", observation_set_id).order("created_at"),
        operation="list laboratory observations",
    ).data or []
    return {"observation_set": observation_set, "observations": observations}


@router.post("/observation-sets/{observation_set_id}/observations")
def create_observation(project_id: str, observation_set_id: str, body: ObservationCreateRequest, client: Client = Depends(get_request_client)):
    observation_set = _project_row(client, "scientific_observation_sets", observation_set_id, project_id, "verify observation set")
    sample = _project_row(client, "canonical_samples", body.canonical_sample_id, project_id, "verify observation sample")
    assay = _project_row(client, "canonical_assay_results", body.canonical_assay_result_id, project_id, "verify observation assay")
    if assay.get("canonical_sample_id") != sample["id"]:
        raise HTTPException(status_code=422, detail="Observation assay is not anchored to the supplied Canonical Sample")
    if assay.get("project_id") != observation_set.get("project_id"):
        raise HTTPException(status_code=403, detail="Cross-project Canonical reference is not allowed")
    if body.laboratory_result_status in {"below_detection", "above_quantification", "missing", "not_reported", "qualified"} and assay.get("value_numeric") is not None:
        raise HTTPException(status_code=422, detail="Qualified, censored, missing, and not-reported values must retain null numeric value")
    return _insert(client, "scientific_laboratory_observations", {
        "id": str(uuid4()), "project_id": project_id, "observation_set_id": observation_set_id,
        "canonical_sample_id": sample["id"], "canonical_assay_result_id": assay["id"],
        "observation_status": body.observation_status, "laboratory_result_status": body.laboratory_result_status,
        "interpretation_readiness": body.interpretation_readiness, "method_context_id": body.method_context_id,
        "limitations": body.limitations, "provenance": {"dataset_id": observation_set.get("dataset_id"), "synthetic": body.synthetic},
        "version": 1, "created_at": _now(),
    }, "create laboratory observation")


@router.post("/method-contexts")
def create_method_context(project_id: str, body: MethodContextCreateRequest, client: Client = Depends(get_request_client)):
    return _insert(client, "scientific_method_contexts", {
        "id": str(uuid4()), "project_id": project_id, "version": 1,
        **body.model_dump(exclude={"synthetic"}),
        "provenance": {**body.provenance, "synthetic": body.synthetic}, "created_at": _now(),
    }, "create method context")


@router.post("/process-tests")
def create_process_test(project_id: str, body: ProcessTestCreateRequest, client: Client = Depends(get_request_client)):
    _project_row(client, "scientific_observation_sets", body.observation_set_id, project_id, "verify process test observation set")
    _project_row(client, "canonical_samples", body.canonical_sample_id, project_id, "verify process test sample")
    if body.test_type.id not in {"flotation", "leaching", "gravity_separation"}:
        raise HTTPException(status_code=422, detail="Unsupported process test type; use flotation, leaching, or gravity_separation")
    observation_id = str(uuid4())
    observation = _insert(client, "scientific_process_test_observations", {
        "id": observation_id, "project_id": project_id, "observation_set_id": body.observation_set_id,
        "canonical_sample_id": body.canonical_sample_id, "test_type": body.test_type.model_dump(),
        "method_context_id": body.method_context_id, "conditions": body.conditions,
        "version": 1, "created_at": _now(), "provenance": {"synthetic": body.synthetic},
    }, "create process test observation")
    result = _insert(client, "scientific_process_test_results", {
        "id": str(uuid4()), "project_id": project_id, "process_observation_id": observation_id,
        "result_status": body.result_status, "outputs": body.outputs,
        "output_units": {key: value.model_dump() for key, value in body.output_units.items()},
        "limitations": body.limitations, "interpretation_readiness": body.interpretation_readiness,
        "version": 1, "created_at": _now(), "provenance": {"synthetic": body.synthetic},
    }, "create process test result")
    return {"observation": observation, "result": result}


@router.get("/observation-sets/{observation_set_id}/history")
def observation_set_history(project_id: str, observation_set_id: str, client: Client = Depends(get_request_client)):
    _project_row(client, "scientific_observation_sets", observation_set_id, project_id, "get observation set history")
    rows = execute_or_http(
        client.table("scientific_observation_sets").select("*").eq("project_id", project_id).eq("lineage_root_id", observation_set_id).order("version"),
        operation="list observation set history",
    ).data or []
    return {"history": rows}


@router.get("/observation-sets/{observation_set_id}/observations/{observation_id}/history")
def observation_history(project_id: str, observation_set_id: str, observation_id: str, client: Client = Depends(get_request_client)):
    _project_row(client, "scientific_observation_sets", observation_set_id, project_id, "verify observation history set")
    rows = execute_or_http(
        client.table("scientific_laboratory_observations").select("*").eq("project_id", project_id).eq("observation_set_id", observation_set_id).eq("lineage_root_id", observation_id).order("version"),
        operation="list laboratory observation history",
    ).data or []
    if not rows:
        raise HTTPException(status_code=404, detail="Observation history not found or not accessible")
    return {"history": rows}


@router.get("/qaqc/rule-sets")
def list_qaqc_rule_sets(project_id: str, client: Client = Depends(get_request_client)):
    # No database-backed registry may be introduced in this section. If a
    # separately approved table exists later, this endpoint can read it; for
    # now it explicitly reports that no selectable persisted registry exists.
    return {
        "project_id": project_id,
        "rule_sets": [],
        "available": False,
        "reason": "No approved persisted QA/QC Rule Set Registry is available",
    }


@router.get("/observation-sets/{observation_set_id}/qaqc/evaluations")
def qaqc_history(project_id: str, observation_set_id: str, client: Client = Depends(get_request_client)):
    _project_row(client, "scientific_observation_sets", observation_set_id, project_id, "verify QA/QC observation set")
    rows = execute_or_http(
        client.table("scientific_qaqc_evaluations").select("*").eq("project_id", project_id).eq("observation_set_id", observation_set_id).order("evaluated_at", desc=True),
        operation="list QA/QC evaluations",
    ).data or []
    return {"evaluations": rows}


@router.post("/observation-sets/{observation_set_id}/qaqc/evaluate")
def evaluate_qaqc(project_id: str, observation_set_id: str, body: QAQCEvaluationRequest, client: Client = Depends(get_request_client)):
    _project_row(client, "scientific_observation_sets", observation_set_id, project_id, "verify QA/QC evaluation observation set")
    try:
        evaluation = evaluate_qaqc_payload(body.model_dump())
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=f"QA/QC evaluation input is invalid: {exc}") from exc
    record = {**evaluation.model_dump(mode="json"), "project_id": project_id, "observation_set_id": observation_set_id}
    persisted = _insert(client, "scientific_qaqc_evaluations", record, "persist QA/QC evaluation")
    return {"evaluation": persisted, "canonical_data_mutated": False}


@router.get("/comparability/assessments")
def comparability_history(project_id: str, client: Client = Depends(get_request_client)):
    rows = execute_or_http(
        client.table("scientific_comparability_assessments").select("*").eq("project_id", project_id).order("created_at", desc=True),
        operation="list comparability assessments",
    ).data or []
    return {"assessments": rows}


@router.post("/comparability/assessments")
def create_comparability_assessment(project_id: str, body: ComparabilityAssessmentRequest, client: Client = Depends(get_request_client)):
    try:
        assessment = assess_comparability_payload(project_id, body.model_dump())
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=f"Comparability input is invalid: {exc}") from exc
    record = {**assessment.model_dump(mode="json"), "project_id": project_id, "created_at": _now()}
    return {"assessment": _insert(client, "scientific_comparability_assessments", record, "persist comparability assessment")}


@router.post("/observation-sets/{observation_set_id}/readiness/evaluate")
def evaluate_readiness(project_id: str, observation_set_id: str, body: ReadinessEvaluationRequest, client: Client = Depends(get_request_client)):
    _project_row(client, "scientific_observation_sets", observation_set_id, project_id, "verify readiness observation set")
    input_data = {**body.input_data, "project_id": project_id, "observation_set_id": observation_set_id}
    try:
        readiness = assess_readiness_payload({"input_data": input_data})
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=f"Readiness input is invalid: {exc}") from exc
    record = {**readiness.model_dump(mode="json"), "project_id": project_id, "observation_set_id": observation_set_id, "created_at": _now()}
    return {"readiness": _insert(client, "scientific_readiness_results", record, "persist scientific readiness")}


@router.post("/method-performance")
def create_method_performance(project_id: str, body: MethodPerformanceCreateRequest, client: Client = Depends(get_request_client)):
    return {"performance": _insert(client, "scientific_analyte_method_performances", {
        "id": str(uuid4()), "project_id": project_id, "version": 1,
        **body.model_dump(exclude={"synthetic"}),
        "measurement_range_min": body.measurement_range_min,
        "measurement_range_max": body.measurement_range_max,
        "provenance": {**body.provenance, "synthetic": body.synthetic}, "created_at": _now(),
    }, "create analyte method performance")}


@router.get("/method-performance")
def list_method_performance(project_id: str, client: Client = Depends(get_request_client)):
    rows = execute_or_http(
        client.table("scientific_analyte_method_performances").select("*").eq("project_id", project_id).order("created_at", desc=True),
        operation="list analyte method performance",
    ).data or []
    return {"performances": rows}


@router.get("/recommendations")
def list_recommendations(project_id: str, observation_set_id: str | None = None, client: Client = Depends(get_request_client)):
    # The structured FollowUpTestRecommendation contract exists in the
    # scientific-analysis layer, but no persistence table or recommendation
    # engine is implemented yet. Do not fabricate recommendations or query a
    # non-existent table; expose an explicit empty/not-generated state.
    return {
        "project_id": project_id,
        "observation_set_id": observation_set_id,
        "recommendations": [],
        "available": False,
        "reason": "No valid persisted Recommendation Engine output is available",
        "advisory_only": True,
        "human_review_required": True,
    }
