"""Supabase persistence adapter for Phase D; database remains the runtime authority."""
from __future__ import annotations

from typing import Any

from supabase import Client

from app.core.supabase_errors import execute_or_http

from .models import (
    AlgorithmExecution,
    AnalysisRequest,
    AnalysisResult,
    ScientificExecutionContext,
    ScientificEvidenceReference,
    ScientificReviewEvent,
)


class ScientificPersistenceRepository:
    """Thin project-scoped adapter; no authorization logic is duplicated here."""

    def __init__(self, client: Client) -> None:
        self.client = client

    def create_request(self, request: AnalysisRequest) -> dict[str, Any]:
        row = {"request_id": request.request_id, "project_id": request.project_id, "payload": request.model_dump(mode="json")}
        return execute_or_http(self.client.table("scientific_analysis_requests").insert(row), operation="create scientific analysis request").data[0]

    def list_requests(self, project_id: str, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        response = execute_or_http(
            self.client.table("scientific_analysis_requests").select("*").eq("project_id", project_id).order("created_at", desc=True).range(offset, offset + min(limit, 100) - 1),
            operation="list scientific analysis requests",
        )
        return response.data or []

    def persist_outcome(
        self,
        *,
        execution: AlgorithmExecution,
        context: ScientificExecutionContext,
        result: AnalysisResult | None,
        evidence_references: list[ScientificEvidenceReference],
    ) -> dict[str, Any]:
        execution_row = {"execution_id": execution.execution_id, "project_id": execution.project_id, **execution.model_dump(mode="json")}
        context_row = {"context_id": context.context_id, "execution_id": context.execution_id, "project_id": context.project_id, **context.model_dump(mode="json")}
        trace_rows = [
            {"execution_id": execution.execution_id, "project_id": execution.project_id, "stage_index": index, **trace.model_dump(mode="json")}
            for index, trace in enumerate(execution.trace, start=1)
        ]
        execute_or_http(self.client.table("scientific_algorithm_executions").insert(execution_row), operation="persist scientific execution")
        execute_or_http(self.client.table("scientific_execution_contexts").insert(context_row), operation="persist scientific execution context")
        if trace_rows:
            execute_or_http(self.client.table("scientific_execution_stage_traces").insert(trace_rows), operation="persist scientific execution trace")
        if result is not None:
            result_row = {"result_id": result.result_id, "execution_id": result.execution_id, "project_id": execution.project_id, **result.model_dump(mode="json")}
            execute_or_http(self.client.table("scientific_analysis_results").insert(result_row), operation="persist scientific result")
        if evidence_references:
            evidence_rows = [
                {"project_id": ref.project_id, **ref.model_dump(mode="json")} for ref in evidence_references
            ]
            execute_or_http(self.client.table("scientific_evidence_references").insert(evidence_rows), operation="persist scientific evidence references")
        return {"execution_id": execution.execution_id, "result_id": result.result_id if result else None}

    def get_execution(self, project_id: str, execution_id: str) -> dict[str, Any] | None:
        response = execute_or_http(
            self.client.table("scientific_algorithm_executions").select("*").eq("project_id", project_id).eq("execution_id", execution_id).limit(1),
            operation="get scientific execution",
        )
        return response.data[0] if response.data else None

    def get_result(self, project_id: str, execution_id: str) -> dict[str, Any] | None:
        response = execute_or_http(
            self.client.table("scientific_analysis_results").select("*").eq("project_id", project_id).eq("execution_id", execution_id).limit(1),
            operation="get scientific result",
        )
        return response.data[0] if response.data else None

    def list_executions(self, project_id: str, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        response = execute_or_http(
            self.client.table("scientific_algorithm_executions").select("*").eq("project_id", project_id).order("created_at", desc=True).range(offset, offset + min(limit, 100) - 1),
            operation="list scientific executions",
        )
        return response.data or []

    def get_trace(self, project_id: str, execution_id: str) -> list[dict[str, Any]]:
        response = execute_or_http(
            self.client.table("scientific_execution_stage_traces").select("*").eq("project_id", project_id).eq("execution_id", execution_id).order("stage_index").limit(100),
            operation="get scientific execution trace",
        )
        return response.data or []

    def create_evidence_reference(self, reference: ScientificEvidenceReference) -> dict[str, Any]:
        return execute_or_http(
            self.client.table("scientific_evidence_references").insert({"project_id": reference.project_id, **reference.model_dump(mode="json")}),
            operation="create scientific evidence reference",
        ).data[0]

    def list_evidence_references(self, project_id: str, execution_id: str) -> list[dict[str, Any]]:
        response = execute_or_http(
            self.client.table("scientific_evidence_references").select("*").eq("project_id", project_id).eq("target_id", execution_id).limit(100),
            operation="list scientific evidence references",
        )
        return response.data or []

    def create_review_event(self, event: ScientificReviewEvent) -> dict[str, Any]:
        return execute_or_http(
            self.client.table("scientific_review_events").insert({"project_id": event.project_id, **event.model_dump(mode="json")}),
            operation="create scientific review event",
        ).data[0]

    def list_review_events(self, project_id: str, target_id: str) -> list[dict[str, Any]]:
        response = execute_or_http(
            self.client.table("scientific_review_events").select("*").eq("project_id", project_id).eq("target_id", target_id).order("review_timestamp", desc=False).limit(100),
            operation="list scientific review events",
        )
        return response.data or []
