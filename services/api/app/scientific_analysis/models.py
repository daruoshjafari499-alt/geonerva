"""Versioned scientific analysis contracts and immutable execution metadata."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class InputReference(BaseModel):
    id: str
    version: int = Field(ge=1)


class InputManifest(BaseModel):
    manifest_version: str = "1.0.0"
    observation_set_id: str
    observation_set_version: int = Field(ge=1)
    canonical_assays: list[InputReference] = Field(default_factory=list)
    laboratory_observations: list[InputReference] = Field(default_factory=list)
    method_context_ids: list[str] = Field(default_factory=list)
    qaqc_evaluation_ids: list[str] = Field(default_factory=list)
    comparability_rule_set_version: str
    input_schema_version: str
    # Legacy requests may omit these values. Execution always replaces them
    # with backend-computed hashes derived from actual content.
    parameter_hash: str | None = Field(default=None, pattern=r"^sha256:[0-9a-f]{64}$")
    input_snapshot_hash: str | None = Field(default=None, pattern=r"^sha256:[0-9a-f]{64}$")
    # Canonical scientific hashing policy; historical values must retain their
    # original version and are never silently reinterpreted.
    hash_schema_version: str = "2.0.0"
    qaqc_rule_set_versions: list[str] = Field(default_factory=list)
    readiness_policy_version: str | None = None
    unit_rule_versions: list[str] = Field(default_factory=list)


class AlgorithmDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    algorithm_id: str
    name: str
    domain: str
    purpose: str
    input_schema_id: str
    output_schema_id: str
    parameter_schema: dict[str, Any] = Field(default_factory=dict)
    required_data: list[str] = Field(default_factory=list)
    validation_rules: list[str] = Field(default_factory=list)
    scientific_references: list[str] = Field(default_factory=list)
    known_limitations: list[str] = Field(default_factory=list)


class AlgorithmVersion(BaseModel):
    algorithm_id: str
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    input_schema_version: str
    output_schema_version: str
    implementation_ref: str = Field(min_length=1)
    artifact_digest: str = Field(min_length=1)
    status: Literal["draft", "experimental", "validated", "deprecated"]
    definition: AlgorithmDefinition


class RuntimeEnvironment(BaseModel):
    python_version: str
    dependency_lock_hash: str
    os_runtime: str
    numeric_precision_policy: str
    timezone: str
    execution_service_version: str
    secret_names_present: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def no_secrets(self) -> "RuntimeEnvironment":
        if self.secret_names_present:
            raise ValueError("runtime environment must not contain secrets or credentials")
        return self


ExecutionStatus = Literal[
    "created", "validating", "requested", "validated", "running", "completed",
    "completed_with_warnings", "partial", "blocked", "failed", "cancelled",
]


StageStatus = Literal[
    "pending", "running", "completed", "completed_with_warnings", "blocked",
    "failed", "skipped",
]


class ExecutionStageTrace(BaseModel):
    stage_name: str
    status: StageStatus
    input_references: list[str] = Field(default_factory=list)
    output_references: list[str] = Field(default_factory=list)
    rule_versions: list[str] = Field(default_factory=list)
    algorithm_version: str | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    failure_reason: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    provenance: dict[str, Any] = Field(default_factory=dict)


class ScientificExecutionContext(BaseModel):
    context_id: str
    execution_id: str
    project_id: str
    request_id: str
    input_manifest: InputManifest
    algorithm_id: str
    algorithm_version: str
    qaqc_rule_set_versions: list[str] = Field(default_factory=list)
    comparability_rule_set_version: str | None = None
    readiness_policy_version: str = "1.0.0"
    parameters: dict[str, Any] = Field(default_factory=dict)
    parameter_hash: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    input_snapshot_hash: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    execution_configuration_hash: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    runtime_environment: RuntimeEnvironment
    trace: list[ExecutionStageTrace] = Field(default_factory=list)
    output_hash: str | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    status: ExecutionStatus = "created"
    provenance: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


class ScientificEvidenceReference(BaseModel):
    """Adapter contract; it references existing EvidenceRecord IDs, not a new evidence entity."""
    reference_id: str
    project_id: str
    evidence_id: str
    evidence_version: int = Field(ge=1)
    target_type: Literal[
        "canonical_assay", "laboratory_observation", "observation_set", "qaqc_evaluation",
        "comparability_assessment", "scientific_readiness", "algorithm_execution", "analysis_result",
        "source_document", "source_dataset",
    ]
    target_id: str
    relation: Literal["SUPPORTS", "CONTRADICTS", "INFORMS", "DERIVED_FROM"]
    reason: str = Field(min_length=1)
    provenance: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    actor_reference: str | None = None


class ScientificReviewEvent(BaseModel):
    """Append-only local event; it never mutates the referenced result or execution."""
    review_event_id: str
    project_id: str
    target_type: Literal["algorithm_execution", "analysis_result", "follow_up_test_recommendation", "qaqc_exception"]
    target_id: str
    target_version: int = Field(ge=1)
    decision: Literal["ACCEPT", "REJECT", "REQUEST_REVISION", "NEEDS_MORE_DATA"]
    reason: str = Field(min_length=1)
    reviewer_reference: str
    review_timestamp: datetime
    evidence_references: list[str] = Field(default_factory=list)
    supersedes_review_event_id: str | None = None


class AlgorithmExecution(BaseModel):
    execution_id: str
    project_id: str
    algorithm_id: str
    algorithm_version: str
    input_schema_id: str
    input_schema_version: str
    input_manifest: InputManifest
    input_snapshot_hash: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    parameter_hash: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    parameters: dict[str, Any] = Field(default_factory=dict)
    environment: RuntimeEnvironment
    status: ExecutionStatus
    output_schema_id: str | None = None
    output_schema_version: str | None = None
    output_hash: str | None = None
    output_payload: dict[str, Any] | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)
    created_by: str
    created_at: datetime
    completed_at: datetime | None = None
    supersedes_execution_id: str | None = None
    context_id: str | None = None
    execution_configuration_hash: str | None = None
    readiness_status: Literal["ready", "ready_with_limitations", "blocked"] | None = None
    trace: list[ExecutionStageTrace] = Field(default_factory=list)


class AnalysisRequest(BaseModel):
    interface_name: Literal["geonerva.scientific-analysis"]
    interface_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    request_id: str
    project_id: str
    purpose: str = Field(min_length=1)
    observation_set_id: str
    algorithm_id: str
    algorithm_version: str
    input_schema_id: str
    input_schema_version: str
    input_manifest: InputManifest
    parameters: dict[str, Any] = Field(default_factory=dict)
    prerequisites: list[str] = Field(default_factory=list)
    requested_by: str


class AnalysisResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    interface_name: Literal["geonerva.scientific-analysis"]
    interface_version: str
    request_id: str
    result_id: str
    execution_id: str
    algorithm_id: str
    algorithm_version: str
    output_schema_id: str
    output_schema_version: str
    status: Literal["completed", "partial", "failed"]
    output: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)
    human_review_required: bool
    review_status: Literal["unreviewed", "accepted", "rejected", "revision_requested"] = "unreviewed"
    output_hash: str
    scientific_status: Literal["ready", "ready_with_limitations"] = "ready"


class SampleCoverageAssessment(BaseModel):
    status: Literal["complete", "partial", "insufficient", "not_assessed"]
    sample_count: int = Field(ge=0)
    spatially_located_count: int = Field(ge=0)
    unlocated_count: int = Field(ge=0)
    coverage_dimensions: dict[str, str] = Field(default_factory=dict)
    missing_information: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class FollowUpTestRecommendation(BaseModel):
    recommendation_id: str
    missing_information: list[str] = Field(default_factory=list)
    suggested_method: str
    reason: str
    expected_question: str
    priority: Literal["low", "medium", "high"]
    source_execution_ids: list[str] = Field(default_factory=list)
    human_review_required: bool = True
