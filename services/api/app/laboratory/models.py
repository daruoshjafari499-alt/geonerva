"""Pydantic contracts for laboratory intelligence; no database coupling."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Provenance(BaseModel):
    model_config = ConfigDict(extra="allow")
    dataset_id: str
    canonical_materialization_run_id: str
    source_row_number: int | None = Field(default=None, ge=1)
    synthetic: bool = False


class ControlledTerm(BaseModel):
    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    vocabulary_version: str = Field(min_length=1)


class LimitSpec(BaseModel):
    value: Decimal | None = None
    unit: str | None = None
    basis: str | None = None


class MethodContext(BaseModel):
    method_context_id: str
    version: int = Field(ge=1)
    laboratory_name: str | None = None
    laboratory_code: str | None = None
    laboratory_accreditation: str | None = None
    instrument_name: str | None = None
    instrument_model: str | None = None
    instrument_id: str | None = None
    analytical_method: ControlledTerm
    method_version: str | None = None
    sample_preparation: ControlledTerm | None = None
    drying: str | None = None
    crushing: str | None = None
    pulverization: str | None = None
    split_method: str | None = None
    digestion_method: ControlledTerm | None = None
    reagent: str | None = None
    digestion_temperature: str | None = None
    digestion_duration: str | None = None
    default_unit: ControlledTerm | None = None
    unit_system: str | None = None
    method_limitations: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)
    supersedes_context_id: str | None = None
    immutable: bool = True


class ObservationSet(BaseModel):
    observation_set_id: str
    project_id: str
    dataset_id: str
    canonical_materialization_run_id: str
    set_kind: ControlledTerm
    status: Literal["draft", "validated", "ready_for_analysis", "superseded", "rejected"] = "draft"
    default_method_context_id: str | None = None
    version: int = Field(default=1, ge=1)
    supersedes_set_id: str | None = None
    source_reference: str | None = None
    provenance: Provenance
    synthetic: bool = False


class CanonicalAssayProjection(BaseModel):
    """Read-only projection; values are sourced from Canonical Assay, never stored on Observation."""
    canonical_assay_result_id: str
    analyte: str
    value_raw: str
    value_numeric: Decimal | None = None
    unit: str | None = None
    qualifier: str | None = None


class LaboratoryObservation(BaseModel):
    observation_id: str
    observation_set_id: str
    project_id: str
    canonical_sample_id: str
    canonical_assay_result_id: str
    observation_status: Literal["recorded", "validated", "usable", "limited", "rejected", "not_assessed"] = "recorded"
    laboratory_result_status: Literal["reported", "below_detection", "above_quantification", "missing", "not_reported", "invalid", "qualified"]
    interpretation_readiness: Literal["not_assessed", "ready", "limited", "human_review_required", "blocked"] = "not_assessed"
    method_context_id: str | None = None
    method_comparability: Literal["not_assessed", "comparable", "conditionally_comparable", "not_comparable"] = "not_assessed"
    limitations: list[str] = Field(default_factory=list)
    provenance: Provenance
    version: int = Field(default=1, ge=1)
    supersedes_observation_id: str | None = None
    created_at: datetime


class AnalyteMethodPerformance(BaseModel):
    performance_id: str
    analyte: ControlledTerm
    method_context_id: str
    version: int = Field(default=1, ge=1)
    detection_limit: LimitSpec | None = None
    quantification_limit: LimitSpec | None = None
    measurement_range_min: Decimal | None = None
    measurement_range_max: Decimal | None = None
    unit: ControlledTerm
    matrix: ControlledTerm | None = None
    measurement_uncertainty: str | None = None
    performance_limitations: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)
    supersedes_performance_id: str | None = None

    @model_validator(mode="after")
    def validate_range(self) -> "AnalyteMethodPerformance":
        if self.measurement_range_min is not None and self.measurement_range_max is not None and self.measurement_range_min > self.measurement_range_max:
            raise ValueError("measurement_range_min must be <= measurement_range_max")
        return self


class QAQCControl(BaseModel):
    qaqc_control_id: str
    project_id: str
    observation_set_id: str
    control_type: Literal["standard", "reference_material", "blank", "duplicate", "replicate", "batch_control", "other"]
    canonical_sample_id: str | None = None
    parent_canonical_sample_id: str | None = None
    duplicate_canonical_sample_id: str | None = None
    canonical_assay_result_id: str | None = None
    analyte: ControlledTerm | None = None
    observed_value_raw: str | None = None
    observed_value_numeric: Decimal | None = None
    observed_unit: ControlledTerm | None = None
    reference_value_raw: str | None = None
    reference_value_numeric: Decimal | None = None
    reference_unit: ControlledTerm | None = None
    reference_uncertainty: str | None = None
    reference_source: str | None = None
    acceptance_tolerance: str | None = None
    batch_reference: str | None = None
    provenance: dict[str, Any] = Field(default_factory=dict)
    version: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def validate_relationship(self) -> "QAQCControl":
        if self.control_type in {"duplicate", "replicate"} and not (self.parent_canonical_sample_id and self.duplicate_canonical_sample_id):
            raise ValueError("duplicate/replicate requires parent and duplicate canonical samples")
        if self.control_type in {"standard", "reference_material"} and not self.reference_source:
            raise ValueError("standard/reference_material requires reference_source")
        return self


class QAQCEvaluation(BaseModel):
    evaluation_id: str
    project_id: str
    observation_set_id: str
    qaqc_control_id: str
    rule_set_id: str
    rule_set_version: str
    result: Literal["not_assessed", "pass", "warning", "fail", "inconclusive", "insufficient_data", "not_applicable"]
    result_classification: Literal["pass", "fail", "warning", "insufficient_data", "not_assessed", "not_applicable"] | None = None
    evaluation_status: Literal["evaluated", "insufficient_data", "not_assessed"] = "evaluated"
    impact_scope: Literal["analyte", "sample", "sample_set", "batch", "observation_set", "project"]
    impact_ids: list[str] = Field(default_factory=list)
    measured_metrics: dict[str, Any] = Field(default_factory=dict)
    observed_value: Decimal | None = None
    reference_value: Decimal | None = None
    acceptance_range: dict[str, Decimal | None] | None = None
    warnings: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    scientific_limitations: list[str] = Field(default_factory=list)
    evidence_references: list[str] = Field(default_factory=list)
    evaluated_at: datetime | None = None
    reviewer_status: Literal["unreviewed", "reviewed", "review_required"] = "unreviewed"
    provenance: dict[str, Any] = Field(default_factory=dict)
    version: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def default_classification(self) -> "QAQCEvaluation":
        if self.result_classification is None:
            self.result_classification = "insufficient_data" if self.result == "inconclusive" else self.result
        return self

    @property
    def metrics(self) -> dict[str, Any]:
        """Phase B response alias; the persisted contract name remains measured_metrics."""
        return self.measured_metrics


class MethodComparabilityAssessment(BaseModel):
    assessment_id: str
    project_id: str
    analyte: ControlledTerm
    left_method_context_id: str
    right_method_context_id: str
    left_unit: ControlledTerm
    right_unit: ControlledTerm
    rule_set_id: str
    rule_set_version: str
    input_observation_set_ids: list[str] = Field(default_factory=list)
    decision: Literal["not_assessed", "comparable", "conditionally_comparable", "not_comparable", "insufficient_information"] = "not_assessed"
    reason: str
    factor_statuses: dict[str, Literal["compatible", "incompatible", "unknown", "not_applicable", "not_assessed"]] = Field(default_factory=dict)
    compatible_factors: list[str] = Field(default_factory=list)
    incompatible_factors: list[str] = Field(default_factory=list)
    unknown_factors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)


class ProcessTestObservation(BaseModel):
    process_observation_id: str
    project_id: str
    observation_set_id: str
    canonical_sample_id: str
    test_type: ControlledTerm
    method_context_id: str | None = None
    conditions: dict[str, Any] = Field(default_factory=dict)
    provenance: Provenance
    version: int = Field(default=1, ge=1)
    supersedes_process_observation_id: str | None = None


class ProcessTestResult(BaseModel):
    process_result_id: str
    process_observation_id: str
    result_status: Literal["reported", "missing", "not_reported", "invalid", "qualified"]
    outputs: dict[str, Any] = Field(default_factory=dict)
    output_units: dict[str, ControlledTerm] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    interpretation_readiness: Literal["not_assessed", "ready", "limited", "human_review_required", "blocked"] = "not_assessed"
    provenance: dict[str, Any] = Field(default_factory=dict)
    version: int = Field(default=1, ge=1)
