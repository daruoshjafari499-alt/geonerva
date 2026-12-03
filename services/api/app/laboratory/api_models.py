"""Request DTOs for the local Laboratory Workflow API.

Domain contracts remain in models.py; these DTOs only describe user commands.
They do not duplicate Canonical Assay values.
"""
from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field

from .models import ControlledTerm


class ObservationSetCreateRequest(BaseModel):
    dataset_id: str
    canonical_materialization_run_id: str
    set_kind: ControlledTerm
    source_reference: str | None = None
    default_method_context_id: str | None = None
    synthetic: bool = False


class ObservationCreateRequest(BaseModel):
    canonical_sample_id: str
    canonical_assay_result_id: str
    laboratory_result_status: Literal[
        "reported", "below_detection", "above_quantification", "missing",
        "not_reported", "invalid", "qualified"
    ]
    method_context_id: str | None = None
    observation_status: Literal[
        "recorded", "validated", "usable", "limited", "rejected", "not_assessed"
    ] = "recorded"
    interpretation_readiness: Literal[
        "not_assessed", "ready", "limited", "human_review_required", "blocked"
    ] = "not_assessed"
    limitations: list[str] = Field(default_factory=list)
    synthetic: bool = False


class MethodContextCreateRequest(BaseModel):
    laboratory_name: str | None = None
    instrument_name: str | None = None
    analytical_method: ControlledTerm
    sample_preparation: ControlledTerm | None = None
    digestion_method: ControlledTerm | None = None
    reagent: str | None = None
    default_unit: ControlledTerm | None = None
    method_limitations: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)
    synthetic: bool = False


class ProcessTestCreateRequest(BaseModel):
    observation_set_id: str
    canonical_sample_id: str
    test_type: ControlledTerm
    method_context_id: str | None = None
    conditions: dict[str, Any] = Field(default_factory=dict)
    result_status: Literal["reported", "missing", "not_reported", "invalid", "qualified"] = "reported"
    outputs: dict[str, Any] = Field(default_factory=dict)
    output_units: dict[str, ControlledTerm] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    interpretation_readiness: Literal[
        "not_assessed", "ready", "limited", "human_review_required", "blocked"
    ] = "not_assessed"
    synthetic: bool = False


class QAQCEvaluationRequest(BaseModel):
    control: dict[str, Any]
    rule_set: dict[str, Any]
    detection_limit: str | None = None
    parent_value: str | None = None
    duplicate_value: str | None = None
    parent_unit: str | None = None
    duplicate_unit: str | None = None
    replicate_values: list[str] = Field(default_factory=list)
    batch_id: str | None = None
    previous_evaluations: list[dict[str, Any]] = Field(default_factory=list)


class ComparabilityAssessmentRequest(BaseModel):
    analyte: ControlledTerm
    left_context: dict[str, Any]
    right_context: dict[str, Any]
    left_performance: dict[str, Any] | None = None
    right_performance: dict[str, Any] | None = None
    left_unit: ControlledTerm
    right_unit: ControlledTerm
    rule_set: dict[str, Any]
    observation_set_ids: list[str] = Field(default_factory=list)


class ReadinessEvaluationRequest(BaseModel):
    input_data: dict[str, Any]


class MethodPerformanceCreateRequest(BaseModel):
    analyte: ControlledTerm
    method_context_id: str
    unit: ControlledTerm
    detection_limit: dict[str, Any] | None = None
    quantification_limit: dict[str, Any] | None = None
    measurement_range_min: str | None = None
    measurement_range_max: str | None = None
    matrix: ControlledTerm | None = None
    measurement_uncertainty: str | None = None
    performance_limitations: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)
    synthetic: bool = False
