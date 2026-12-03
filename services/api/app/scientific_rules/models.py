"""Versioned, immutable-by-convention scientific rule contracts."""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from app.laboratory.models import QAQCEvaluation


class QAQCRuleSet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_set_id: str
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    purpose: Literal["descriptive_statistics", "geochemical_interpretation", "multi_element", "batch_review", "custom"]
    source: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    crm_tolerance_absolute: Decimal | None = None
    blank_threshold_multiplier: Decimal | None = None
    duplicate_rpd_max: Decimal | None = None
    replicate_cv_max_percent: Decimal | None = None
    minimum_replicates: int = Field(default=2, ge=2)
    required_control_types: list[str] = Field(default_factory=list)
    published: bool = False


RuleEvaluationResult = QAQCEvaluation


class FactorAssessment(BaseModel):
    factor: str
    status: Literal["compatible", "incompatible", "unknown", "not_applicable", "not_assessed"]
    reason: str


class ComparabilityRuleSet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_set_id: str
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    source: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    required_factors: list[str] = Field(default_factory=list)
    explicitly_compatible_method_pairs: list[tuple[str, str]] = Field(default_factory=list)
    explicitly_incompatible_method_pairs: list[tuple[str, str]] = Field(default_factory=list)
    allowed_unit_conversions: list[str] = Field(default_factory=list)
    published: bool = False


class UnitConversionRule(BaseModel):
    conversion_id: str
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    from_unit: str
    to_unit: str
    quantity_kind: str
    factor: Decimal
    source: str
    rationale: str
    published: bool = False


class ScientificReadinessInput(BaseModel):
    project_id: str
    observation_set_id: str
    algorithm_id: str
    has_canonical_assays: bool
    mapping_materialization_valid: bool
    has_method_context: bool
    method_performance_status: Literal["available", "missing", "not_assessed"]
    qaqc_results: list[RuleEvaluationResult] = Field(default_factory=list)
    qualified_or_censored_count: int = Field(default=0, ge=0)
    unit_consistency: Literal["consistent", "inconsistent", "not_assessed"]
    sample_information_status: Literal["sufficient", "limited", "not_assessed"]
    spatial_information_required: bool = False
    spatial_information_available: bool = False
    method_comparability: Literal["comparable", "conditionally_comparable", "not_comparable", "not_assessed"] = "not_assessed"
    allow_qaqc_warnings: bool = True
    allow_qaqc_failures: bool = False


class ScientificReadinessResult(BaseModel):
    project_id: str
    observation_set_id: str
    algorithm_id: str
    status: Literal["ready", "ready_with_limitations", "blocked"]
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    scientific_limitations: list[str] = Field(default_factory=list)
    blocking_evaluation_ids: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)
