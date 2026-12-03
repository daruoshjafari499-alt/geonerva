"""Phase D Scientific Execution API; thin RLS-passthrough layer."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from supabase import Client

from app.core.supabase_client import get_request_client
from app.scientific_analysis.defaults import build_default_registry, default_runtime_environment
from app.scientific_analysis.models import (
    AnalysisRequest,
    ScientificEvidenceReference,
    ScientificReviewEvent,
)
from app.scientific_analysis.orchestrator import ScientificExecutionOrchestrator
from app.scientific_analysis.persistence import ScientificPersistenceRepository
from app.scientific_rules.models import RuleEvaluationResult, ScientificReadinessInput

router = APIRouter(prefix="/api/v1/projects/{project_id}/scientific", tags=["scientific-execution"])


class StartExecutionRequest(BaseModel):
    analysis_request: AnalysisRequest
    records: list[dict[str, Any]] = Field(default_factory=list)
    readiness_input: ScientificReadinessInput
    qaqc_evaluations: list[RuleEvaluationResult] = Field(default_factory=list)
    qaqc_failure_policy: Literal["retain_with_warning", "exclude", "block"] = "retain_with_warning"
    not_comparable_policy: Literal["separate", "exclude", "block"] = "separate"
    evidence_references: list[ScientificEvidenceReference] = Field(default_factory=list)


class ReviewRequest(BaseModel):
    event: ScientificReviewEvent


def _repository(client: Client) -> ScientificPersistenceRepository:
    return ScientificPersistenceRepository(client)


def _assert_project(path_project_id: str, body_project_id: str) -> None:
    if path_project_id != body_project_id:
        raise HTTPException(status_code=422, detail="project_id does not match the request payload")


@router.post("/analysis-requests")
def create_analysis_request(project_id: str, request: AnalysisRequest, client: Client = Depends(get_request_client)):
    _assert_project(project_id, request.project_id)
    return {"request": _repository(client).create_request(request)}


@router.get("/analysis-requests")
def list_analysis_requests(project_id: str, limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0), client: Client = Depends(get_request_client)):
    return {"requests": _repository(client).list_requests(project_id, limit=limit, offset=offset), "limit": limit, "offset": offset}


@router.get("/algorithms")
def list_algorithms(project_id: str, client: Client = Depends(get_request_client)):
    """Expose only code-backed, immutable algorithm definitions."""
    del project_id, client  # path and auth are retained for project-scoped access.
    registry = build_default_registry()
    return {"algorithms": [version.model_dump(mode="json") for version in registry.list_versions()]}


@router.post("/executions")
def start_execution(project_id: str, body: StartExecutionRequest, client: Client = Depends(get_request_client)):
    request = body.analysis_request
    _assert_project(project_id, request.project_id)
    _assert_project(project_id, body.readiness_input.project_id)
    if body.readiness_input.observation_set_id != request.observation_set_id:
        raise HTTPException(status_code=422, detail="readiness input does not match the analysis request")
    # The same registry instance must back the orchestrator and runner.
    registry = build_default_registry()
    from app.scientific_analysis.runner import AlgorithmRunner
    orchestrator = ScientificExecutionOrchestrator(registry, runner=AlgorithmRunner(registry, environment=default_runtime_environment()))
    outcome = orchestrator.run(
        request,
        body.records,
        readiness_input=body.readiness_input,
        qaqc_evaluations=body.qaqc_evaluations,
        qaqc_failure_policy=body.qaqc_failure_policy,
        not_comparable_policy=body.not_comparable_policy,
        evidence_references=body.evidence_references,
    )
    persisted = _repository(client).persist_outcome(
        execution=outcome.execution,
        context=outcome.context,
        result=outcome.result,
        evidence_references=outcome.evidence_references,
    )
    return {"execution": outcome.execution.model_dump(mode="json"), "result": outcome.result.model_dump(mode="json") if outcome.result else None, "persistence": persisted}


@router.get("/executions/{execution_id}")
def get_execution(project_id: str, execution_id: str, client: Client = Depends(get_request_client)):
    execution = _repository(client).get_execution(project_id, execution_id)
    if execution is None:
        raise HTTPException(status_code=404, detail="Execution not found or not accessible")
    return {"execution": execution}


@router.get("/executions/{execution_id}/result")
def get_result(project_id: str, execution_id: str, client: Client = Depends(get_request_client)):
    result = _repository(client).get_result(project_id, execution_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Result not found or not accessible")
    return {"result": result}


@router.get("/executions")
def list_executions(project_id: str, limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0), client: Client = Depends(get_request_client)):
    return {"executions": _repository(client).list_executions(project_id, limit=limit, offset=offset), "limit": limit, "offset": offset}


@router.get("/executions/{execution_id}/trace")
def get_trace(project_id: str, execution_id: str, client: Client = Depends(get_request_client)):
    execution = _repository(client).get_execution(project_id, execution_id)
    if execution is None:
        raise HTTPException(status_code=404, detail="Execution not found or not accessible")
    return {"trace": _repository(client).get_trace(project_id, execution_id)}


@router.get("/executions/{execution_id}/evidence")
def list_evidence(project_id: str, execution_id: str, client: Client = Depends(get_request_client)):
    return {"evidence_references": _repository(client).list_evidence_references(project_id, execution_id)}


@router.post("/evidence-references")
def create_evidence(project_id: str, reference: ScientificEvidenceReference, client: Client = Depends(get_request_client)):
    _assert_project(project_id, reference.project_id)
    if reference.target_type not in {"algorithm_execution", "analysis_result"}:
        raise HTTPException(status_code=422, detail="Phase D API accepts execution/result scientific targets only")
    return {"evidence_reference": _repository(client).create_evidence_reference(reference)}


@router.post("/executions/{execution_id}/reviews")
def create_review(project_id: str, execution_id: str, body: ReviewRequest, client: Client = Depends(get_request_client)):
    event = body.event
    _assert_project(project_id, event.project_id)
    if event.target_id != execution_id:
        raise HTTPException(status_code=422, detail="review target does not match the execution path")
    execution = _repository(client).get_execution(project_id, execution_id)
    if execution is None:
        raise HTTPException(status_code=404, detail="Execution not found or not accessible")
    return {"review": _repository(client).create_review_event(event)}


@router.get("/executions/{execution_id}/reviews")
def list_reviews(project_id: str, execution_id: str, client: Client = Depends(get_request_client)):
    return {"reviews": _repository(client).list_review_events(project_id, execution_id)}
