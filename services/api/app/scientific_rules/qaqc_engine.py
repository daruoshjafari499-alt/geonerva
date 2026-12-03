"""Conservative, parameter-driven QA/QC evaluations with explicit limitations."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from statistics import mean, pstdev
from uuid import uuid4

from app.laboratory.models import QAQCControl

from .models import QAQCRuleSet, RuleEvaluationResult


def _base(control: QAQCControl, rule_set: QAQCRuleSet, *, status: str, classification: str, metrics=None, warnings=None, missing=None, limitations=None, observed=None, reference=None, acceptance=None, scope="observation_set", ids=None) -> RuleEvaluationResult:
    return RuleEvaluationResult(
        evaluation_id=str(uuid4()), project_id=control.project_id, observation_set_id=control.observation_set_id,
        qaqc_control_id=control.qaqc_control_id, rule_set_id=rule_set.rule_set_id, rule_set_version=rule_set.version,
        result=classification, evaluation_status=status, result_classification=classification, measured_metrics=metrics or {}, observed_value=observed,
        reference_value=reference, acceptance_range=acceptance, warnings=warnings or [], missing_information=missing or [],
        scientific_limitations=limitations or [], impact_scope=scope, impact_ids=ids or [control.observation_set_id],
        provenance={"control_type": control.control_type, "synthetic": bool(control.provenance.get("synthetic", False))},
        evaluated_at=datetime.now(timezone.utc),
    )


def evaluate_crm(control: QAQCControl, rule_set: QAQCRuleSet) -> RuleEvaluationResult:
    missing = []
    if control.observed_value_numeric is None:
        missing.append("observed numeric value")
    if control.reference_value_numeric is None:
        missing.append("certified reference value")
    if not control.observed_unit or not control.reference_unit:
        missing.append("observed and reference units")
    elif control.observed_unit.id != control.reference_unit.id:
        return _base(control, rule_set, status="evaluated", classification="not_assessed", warnings=["observed and reference units are incompatible"], limitations=["No unit conversion was applied implicitly"], scope="analyte", ids=[control.analyte.id] if control.analyte else None)
    if rule_set.crm_tolerance_absolute is None:
        missing.append("CRM-specific acceptance tolerance")
    if missing:
        return _base(control, rule_set, status="insufficient_data", classification="insufficient_data", missing=missing, scope="analyte", ids=[control.analyte.id] if control.analyte else None)
    deviation = control.observed_value_numeric - control.reference_value_numeric
    passed = abs(deviation) <= rule_set.crm_tolerance_absolute
    return _base(control, rule_set, status="evaluated", classification="pass" if passed else "fail", metrics={"deviation": deviation, "absolute_deviation": abs(deviation)}, observed=control.observed_value_numeric, reference=control.reference_value_numeric, acceptance={"min": control.reference_value_numeric - rule_set.crm_tolerance_absolute, "max": control.reference_value_numeric + rule_set.crm_tolerance_absolute}, scope="analyte", ids=[control.analyte.id] if control.analyte else None)


def evaluate_blank(control: QAQCControl, rule_set: QAQCRuleSet, *, detection_limit: Decimal | None) -> RuleEvaluationResult:
    missing = []
    if control.observed_value_numeric is None:
        missing.append("blank observed numeric value")
    if detection_limit is None:
        missing.append("analyte-specific detection limit")
    if rule_set.blank_threshold_multiplier is None:
        missing.append("blank threshold multiplier from rule set")
    if missing:
        return _base(control, rule_set, status="insufficient_data", classification="insufficient_data", missing=missing, limitations=["Blank cannot be interpreted without an analyte/method-specific DL and explicit policy"], scope="batch", ids=[control.batch_reference or control.observation_set_id])
    threshold = detection_limit * rule_set.blank_threshold_multiplier
    value = control.observed_value_numeric
    if value <= threshold:
        return _base(control, rule_set, status="evaluated", classification="pass", metrics={"detection_limit": detection_limit, "threshold": threshold}, observed=value, acceptance={"min": None, "max": threshold}, scope="batch", ids=[control.batch_reference or control.observation_set_id])
    return _base(control, rule_set, status="evaluated", classification="warning", metrics={"detection_limit": detection_limit, "threshold": threshold, "excess": value - threshold}, warnings=["blank result exceeds the configured DL-relative threshold; possible contamination requires review"], limitations=["A non-zero Blank is not by itself proof of contamination"], observed=value, acceptance={"min": None, "max": threshold}, scope="batch", ids=[control.batch_reference or control.observation_set_id])


def evaluate_duplicate(control: QAQCControl, rule_set: QAQCRuleSet, *, parent_value: Decimal | None, duplicate_value: Decimal | None, parent_unit: str | None, duplicate_unit: str | None, near_detection_limit: bool = False) -> RuleEvaluationResult:
    missing = []
    if parent_value is None or duplicate_value is None:
        missing.append("numeric parent and duplicate values")
    if parent_unit is None or duplicate_unit is None:
        missing.append("parent and duplicate units")
    elif parent_unit != duplicate_unit:
        return _base(control, rule_set, status="evaluated", classification="not_assessed", warnings=["duplicate units are incompatible"], scope="sample", ids=[control.parent_canonical_sample_id or "unknown", control.duplicate_canonical_sample_id or "unknown"])
    if rule_set.duplicate_rpd_max is None:
        missing.append("duplicate-specific RPD threshold")
    if near_detection_limit:
        missing.append("values are near the detection limit; RPD may be unstable")
    if missing:
        return _base(control, rule_set, status="insufficient_data", classification="insufficient_data", missing=missing, limitations=["RPD is not reliable for qualified or near-DL values"], scope="sample", ids=[control.parent_canonical_sample_id or "unknown", control.duplicate_canonical_sample_id or "unknown"])
    denominator = (abs(parent_value) + abs(duplicate_value)) / Decimal(2)
    if denominator == 0:
        return _base(control, rule_set, status="insufficient_data", classification="insufficient_data", missing=["non-zero denominator for RPD"], scope="sample", ids=[control.parent_canonical_sample_id or "unknown", control.duplicate_canonical_sample_id or "unknown"])
    rpd = abs(parent_value - duplicate_value) / denominator * Decimal(100)
    return _base(control, rule_set, status="evaluated", classification="pass" if rpd <= rule_set.duplicate_rpd_max else "fail", metrics={"rpd_percent": rpd}, scope="sample", ids=[control.parent_canonical_sample_id or "unknown", control.duplicate_canonical_sample_id or "unknown"])


def evaluate_replicates(control: QAQCControl, rule_set: QAQCRuleSet, values: list[Decimal]) -> RuleEvaluationResult:
    if len(values) < rule_set.minimum_replicates:
        return _base(control, rule_set, status="insufficient_data", classification="insufficient_data", missing=[f"at least {rule_set.minimum_replicates} numeric replicate values"], scope="sample", ids=[control.canonical_sample_id or control.observation_set_id])
    if rule_set.replicate_cv_max_percent is None:
        return _base(control, rule_set, status="not_assessed", classification="not_assessed", missing=["replicate CV threshold"], scope="sample", ids=[control.canonical_sample_id or control.observation_set_id])
    average = Decimal(str(mean(values)))
    spread = Decimal(str(pstdev([float(value) for value in values])))
    if average == 0:
        return _base(control, rule_set, status="insufficient_data", classification="insufficient_data", missing=["non-zero mean for CV"], scope="sample", ids=[control.canonical_sample_id or control.observation_set_id])
    cv = spread / abs(average) * Decimal(100)
    return _base(control, rule_set, status="evaluated", classification="pass" if cv <= rule_set.replicate_cv_max_percent else "fail", metrics={"replicate_count": len(values), "mean": average, "standard_deviation_population": spread, "cv_percent": cv}, scope="sample", ids=[control.canonical_sample_id or control.observation_set_id])


def evaluate_batch(control: QAQCControl, rule_set: QAQCRuleSet, evaluations: list[RuleEvaluationResult], *, batch_id: str) -> RuleEvaluationResult:
    present = {evaluation.provenance.get("control_type") for evaluation in evaluations}
    missing_controls = sorted(set(rule_set.required_control_types) - present)
    failed = [evaluation.evaluation_id for evaluation in evaluations if evaluation.result_classification == "fail"]
    if missing_controls and not evaluations:
        classification = "insufficient_data"
        status = "insufficient_data"
    elif failed:
        classification = "warning"
        status = "evaluated"
    elif missing_controls:
        classification = "warning"
        status = "evaluated"
    else:
        classification = "pass"
        status = "evaluated"
    return RuleEvaluationResult(
        evaluation_id=str(uuid4()), project_id=control.project_id, observation_set_id=control.observation_set_id,
        qaqc_control_id=control.qaqc_control_id, rule_set_id=rule_set.rule_set_id, rule_set_version=rule_set.version,
        result=classification, evaluation_status=status, result_classification=classification, measured_metrics={"evaluated_control_count": len(evaluations), "failed_evaluation_ids": failed},
        warnings=["one or more controls failed; impact is limited to the configured batch scope"] if failed else [],
        missing_information=["missing control types: " + ", ".join(missing_controls)] if missing_controls else [],
        scientific_limitations=["Batch failure does not mutate or delete Canonical Assay results"], impact_scope="batch",
        impact_ids=[batch_id], provenance={"control_type": "batch_control", "synthetic": bool(control.provenance.get("synthetic", False))},
        evaluated_at=datetime.now(timezone.utc),
    )
