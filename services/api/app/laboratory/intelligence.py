"""Adapters from API payloads to the existing pure scientific engines."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import uuid4

from app.laboratory.models import (
    AnalyteMethodPerformance,
    ControlledTerm,
    MethodComparabilityAssessment,
    MethodContext,
    QAQCControl,
)
from app.scientific_rules.comparability_engine import assess_method_comparability
from app.scientific_rules.models import ComparabilityRuleSet, QAQCRuleSet, ScientificReadinessInput
from app.scientific_rules.qaqc_engine import evaluate_batch, evaluate_blank, evaluate_crm, evaluate_duplicate, evaluate_replicates
from app.scientific_rules.readiness import assess_scientific_readiness


def _decimal(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def evaluate_qaqc_payload(payload: dict[str, Any]):
    control = QAQCControl.model_validate(payload["control"])
    rule_set = QAQCRuleSet.model_validate(payload["rule_set"])
    kind = control.control_type
    if kind in {"standard", "reference_material"}:
        return evaluate_crm(control, rule_set)
    if kind == "blank":
        return evaluate_blank(control, rule_set, detection_limit=_decimal(payload.get("detection_limit")))
    if kind == "duplicate":
        return evaluate_duplicate(
            control, rule_set,
            parent_value=_decimal(payload.get("parent_value")),
            duplicate_value=_decimal(payload.get("duplicate_value")),
            parent_unit=payload.get("parent_unit"), duplicate_unit=payload.get("duplicate_unit"),
        )
    if kind == "replicate":
        return evaluate_replicates(control, rule_set, [_decimal(value) for value in payload.get("replicate_values", []) if _decimal(value) is not None])
    if kind == "batch_control":
        from app.laboratory.models import QAQCEvaluation
        evaluations = [QAQCEvaluation.model_validate(item) for item in payload.get("previous_evaluations", [])]
        return evaluate_batch(control, rule_set, evaluations, batch_id=payload.get("batch_id") or control.observation_set_id)
    raise ValueError(f"unsupported QA/QC control type: {kind}")


def assess_comparability_payload(project_id: str, payload: dict[str, Any]) -> MethodComparabilityAssessment:
    return assess_method_comparability(
        project_id=project_id, assessment_id=str(uuid4()),
        analyte=ControlledTerm.model_validate(payload["analyte"]),
        left_context=MethodContext.model_validate(payload["left_context"]),
        right_context=MethodContext.model_validate(payload["right_context"]),
        left_performance=AnalyteMethodPerformance.model_validate(payload["left_performance"]) if payload.get("left_performance") else None,
        right_performance=AnalyteMethodPerformance.model_validate(payload["right_performance"]) if payload.get("right_performance") else None,
        left_unit=ControlledTerm.model_validate(payload["left_unit"]),
        right_unit=ControlledTerm.model_validate(payload["right_unit"]),
        rule_set=ComparabilityRuleSet.model_validate(payload["rule_set"]),
        observation_set_ids=payload.get("observation_set_ids", []),
    )


def assess_readiness_payload(payload: dict[str, Any]):
    return assess_scientific_readiness(ScientificReadinessInput.model_validate(payload["input_data"]))
