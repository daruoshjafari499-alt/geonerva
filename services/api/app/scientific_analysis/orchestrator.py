"""Local-only orchestration of the existing Phase A and Phase B scientific engines."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from app.scientific_rules.models import RuleEvaluationResult, ScientificReadinessInput
from app.scientific_rules.readiness import assess_scientific_readiness
from app.scientific_rules.statistics_integration import prepare_statistics_input

from .models import (
    AlgorithmExecution,
    AnalysisRequest,
    AnalysisResult,
    ExecutionStageTrace,
    ScientificExecutionContext,
    ScientificEvidenceReference,
    ScientificReviewEvent,
)
from .registry import AlgorithmRegistry, input_snapshot_hash, parameter_hash, sha256_hash
from .runner import AlgorithmRunner


class OrchestrationOutcome:
    """In-memory outcome; no persistence or API behavior is implied."""

    def __init__(
        self,
        *,
        execution: AlgorithmExecution,
        context: ScientificExecutionContext,
        result: AnalysisResult | None,
        evidence_references: list[ScientificEvidenceReference],
    ) -> None:
        self.execution = execution
        self.context = context
        self.result = result
        self.evidence_references = evidence_references


class ScientificExecutionOrchestrator:
    """Coordinates existing rule engines and the existing AlgorithmRunner."""

    def __init__(
        self,
        registry: AlgorithmRegistry,
        *,
        runner: AlgorithmRunner,
        readiness_policy_version: str = "1.0.0",
    ) -> None:
        self.registry = registry
        self.runner = runner
        self.readiness_policy_version = readiness_policy_version

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    @staticmethod
    def _stage(
        name: str,
        status: Literal["completed", "completed_with_warnings", "blocked", "failed", "skipped"],
        *,
        started: datetime,
        inputs: list[str] | None = None,
        outputs: list[str] | None = None,
        rules: list[str] | None = None,
        algorithm_version: str | None = None,
        warnings: list[str] | None = None,
        limitations: list[str] | None = None,
        failure_reason: str | None = None,
    ) -> ExecutionStageTrace:
        return ExecutionStageTrace(
            stage_name=name,
            status=status,
            input_references=inputs or [],
            output_references=outputs or [],
            rule_versions=rules or [],
            algorithm_version=algorithm_version,
            warnings=warnings or [],
            limitations=limitations or [],
            failure_reason=failure_reason,
            started_at=started,
            completed_at=ScientificExecutionOrchestrator._now(),
            provenance={"synthetic_or_local": True},
        )

    def run(
        self,
        request: AnalysisRequest,
        records: list[dict[str, Any]],
        *,
        readiness_input: ScientificReadinessInput,
        qaqc_evaluations: list[RuleEvaluationResult] | None = None,
        qaqc_failure_policy: Literal["retain_with_warning", "exclude", "block"] = "retain_with_warning",
        not_comparable_policy: Literal["separate", "exclude", "block"] = "separate",
        evidence_references: list[ScientificEvidenceReference] | None = None,
        supersedes_execution_id: str | None = None,
    ) -> OrchestrationOutcome:
        created = self._now()
        execution_id = str(uuid4())
        # Request hashes are advisory only. The backend is authoritative for
        # the actual records and parameter dictionary used by this execution.
        request = request.model_copy(update={"input_manifest": request.input_manifest.model_copy(update={
            "parameter_hash": parameter_hash(request.parameters),
            "input_snapshot_hash": input_snapshot_hash(records, request.input_schema_version),
        })})
        definition, _ = self.registry.get(request.algorithm_id, request.algorithm_version)
        qaqc_versions = list(request.input_manifest.qaqc_rule_set_versions)
        configuration_hash = sha256_hash({
            "algorithm_id": request.algorithm_id,
            "algorithm_version": request.algorithm_version,
            "input_manifest": request.input_manifest.model_dump(mode="json"),
            "parameters": request.parameters,
            "qaqc_rule_set_versions": qaqc_versions,
            "readiness_policy_version": self.readiness_policy_version,
        })
        trace: list[ExecutionStageTrace] = []
        warnings: list[str] = []
        limitations: list[str] = []

        readiness = assess_scientific_readiness(readiness_input.model_copy(update={"qaqc_results": qaqc_evaluations or []}))
        warnings.extend(readiness.warnings)
        limitations.extend(readiness.scientific_limitations)
        readiness_stage_status = "completed_with_warnings" if readiness.status == "ready_with_limitations" else "completed"
        trace.append(self._stage(
            "scientific_readiness", readiness_stage_status,
            started=created,
            inputs=[request.input_manifest.observation_set_id],
            outputs=[readiness.status],
            rules=[self.readiness_policy_version],
            warnings=readiness.warnings,
            limitations=readiness.scientific_limitations + readiness.missing_information,
        ))

        base_kwargs = dict(
            execution_id=execution_id,
            project_id=request.project_id,
            algorithm_id=request.algorithm_id,
            algorithm_version=request.algorithm_version,
            input_schema_id=request.input_schema_id,
            input_schema_version=request.input_schema_version,
            input_manifest=request.input_manifest,
            input_snapshot_hash=request.input_manifest.input_snapshot_hash,
            parameter_hash=request.input_manifest.parameter_hash,
            parameters=request.parameters,
            environment=self.runner.environment,
            output_schema_id=definition.definition.output_schema_id,
            output_schema_version=definition.output_schema_version,
            provenance={"synthetic_or_local": True, "readiness_reasons": readiness.reasons},
            created_by=request.requested_by,
            created_at=created,
            supersedes_execution_id=supersedes_execution_id,
            context_id=f"ctx-{execution_id}",
            execution_configuration_hash=configuration_hash,
            readiness_status=readiness.status,
        )

        if readiness.status == "blocked":
            trace.append(self._stage(
                "algorithm_runner", "blocked", started=self._now(),
                inputs=[request.request_id], algorithm_version=request.algorithm_version,
                failure_reason="Scientific Readiness is BLOCKED; AlgorithmRunner was not invoked",
            ))
            execution = AlgorithmExecution(**base_kwargs, status="blocked", trace=trace, warnings=warnings,
                                           limitations=limitations + readiness.missing_information)
            context = ScientificExecutionContext(
                context_id=f"ctx-{execution_id}", execution_id=execution_id, project_id=request.project_id,
                request_id=request.request_id, input_manifest=request.input_manifest,
                algorithm_id=request.algorithm_id, algorithm_version=request.algorithm_version,
                qaqc_rule_set_versions=qaqc_versions,
                comparability_rule_set_version=request.input_manifest.comparability_rule_set_version,
                readiness_policy_version=self.readiness_policy_version, parameters=request.parameters,
                parameter_hash=request.input_manifest.parameter_hash, input_snapshot_hash=request.input_manifest.input_snapshot_hash,
                execution_configuration_hash=configuration_hash, runtime_environment=self.runner.environment,
                trace=trace, warnings=warnings, limitations=execution.limitations, status="blocked",
                provenance={"synthetic_or_local": True}, created_at=created,
            )
            return OrchestrationOutcome(execution=execution, context=context, result=None, evidence_references=evidence_references or [])

        prepared = prepare_statistics_input(
            records,
            qaqc_evaluations=qaqc_evaluations,
            qaqc_failure_policy=qaqc_failure_policy,
            not_comparable_policy=not_comparable_policy,
        )
        warnings.extend(prepared["warnings"])
        limitations.extend(prepared["limitations"])
        trace.append(self._stage(
            "statistics_input_preparation",
            "completed_with_warnings" if prepared["warnings"] or prepared["limitations"] else "completed",
            started=self._now(), inputs=[request.input_manifest.observation_set_id],
            outputs=[f"records:{len(prepared['records'])}"],
            warnings=prepared["warnings"], limitations=prepared["limitations"],
        ))

        execution_records = prepared["records"]
        execution_request = request
        if execution_records != records:
            derived_manifest = request.input_manifest.model_copy(update={
                "input_snapshot_hash": input_snapshot_hash(execution_records, request.input_schema_version)
            })
            execution_request = request.model_copy(update={"input_manifest": derived_manifest})
            limitations.append("statistics input was filtered by explicit policy; execution uses a derived snapshot")

        trace.append(self._stage(
            "algorithm_runner", "running", started=self._now(),
            inputs=[request.input_manifest.input_snapshot_hash], algorithm_version=request.algorithm_version,
        ))
        try:
            result = self.runner.run(execution_request, execution_records, execution_id=execution_id)
        except Exception as exc:
            trace[-1] = self._stage(
                "algorithm_runner", "failed", started=self._now(),
                inputs=[request.input_manifest.input_snapshot_hash], algorithm_version=request.algorithm_version,
                failure_reason=str(exc),
            )
            execution = AlgorithmExecution(**base_kwargs, status="failed", trace=trace, warnings=warnings, limitations=limitations)
            context = ScientificExecutionContext(
                context_id=f"ctx-{execution_id}", execution_id=execution_id, project_id=request.project_id,
                request_id=request.request_id, input_manifest=execution_request.input_manifest,
                algorithm_id=request.algorithm_id, algorithm_version=request.algorithm_version,
                qaqc_rule_set_versions=qaqc_versions, comparability_rule_set_version=request.input_manifest.comparability_rule_set_version,
                readiness_policy_version=self.readiness_policy_version, parameters=request.parameters,
                parameter_hash=request.input_manifest.parameter_hash, input_snapshot_hash=execution_request.input_manifest.input_snapshot_hash,
                execution_configuration_hash=configuration_hash, runtime_environment=self.runner.environment,
                trace=trace, warnings=warnings, limitations=limitations, status="failed",
                provenance={"synthetic_or_local": True}, created_at=created,
            )
            return OrchestrationOutcome(execution=execution, context=context, result=None, evidence_references=evidence_references or [])

        trace[-1] = self._stage(
            "algorithm_runner", "completed_with_warnings" if result.limitations else "completed",
            started=self._now(), inputs=[execution_request.input_manifest.input_snapshot_hash],
            outputs=[result.execution_id, result.output_hash], algorithm_version=request.algorithm_version,
            warnings=result.warnings, limitations=result.limitations,
        )
        all_warnings = sorted(set(warnings + result.warnings))
        all_limitations = sorted(set(limitations + result.limitations))
        result = result.model_copy(update={
            "warnings": all_warnings, "limitations": all_limitations,
            "scientific_status": "ready_with_limitations" if readiness.status == "ready_with_limitations" or all_limitations else "ready",
        })
        execution = AlgorithmExecution(**base_kwargs, status="completed_with_warnings" if all_limitations else "completed", trace=trace,
                                       output_hash=result.output_hash, output_payload=result.output,
                                       warnings=all_warnings, limitations=all_limitations)
        context = ScientificExecutionContext(
            context_id=f"ctx-{execution_id}", execution_id=execution_id, project_id=request.project_id,
            request_id=request.request_id, input_manifest=execution_request.input_manifest,
            algorithm_id=request.algorithm_id, algorithm_version=request.algorithm_version,
            qaqc_rule_set_versions=qaqc_versions, comparability_rule_set_version=request.input_manifest.comparability_rule_set_version,
            readiness_policy_version=self.readiness_policy_version, parameters=request.parameters,
            parameter_hash=request.input_manifest.parameter_hash, input_snapshot_hash=execution_request.input_manifest.input_snapshot_hash,
            execution_configuration_hash=configuration_hash, runtime_environment=self.runner.environment,
            trace=trace, output_hash=result.output_hash, warnings=all_warnings, limitations=all_limitations,
            status=execution.status, provenance={"synthetic_or_local": True}, created_at=created,
            started_at=created, completed_at=self._now(),
        )
        return OrchestrationOutcome(execution=execution, context=context, result=result, evidence_references=evidence_references or [])

    @staticmethod
    def validate_review_target(review: ScientificReviewEvent, *, execution: AlgorithmExecution, result: AnalysisResult | None) -> None:
        if review.project_id != execution.project_id:
            raise ValueError("review target must belong to the same project as execution")
        valid_ids = {execution.execution_id}
        if result is not None:
            valid_ids.add(result.execution_id)
        if review.target_id not in valid_ids:
            raise ValueError("review target does not reference this execution or its result")
