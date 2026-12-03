"""Deterministic, explicit method comparability; no name-based scientific assumptions."""
from __future__ import annotations

from app.laboratory.models import AnalyteMethodPerformance, ControlledTerm, MethodComparabilityAssessment, MethodContext

from .models import ComparabilityRuleSet


def _term_id(term: ControlledTerm | None) -> str | None:
    return term.id if term else None


def assess_method_comparability(*, project_id: str, assessment_id: str, analyte: ControlledTerm, left_context: MethodContext, right_context: MethodContext, left_performance: AnalyteMethodPerformance | None, right_performance: AnalyteMethodPerformance | None, left_unit: ControlledTerm, right_unit: ControlledTerm, rule_set: ComparabilityRuleSet, observation_set_ids: list[str] | None = None) -> MethodComparabilityAssessment:
    factors: dict[str, str] = {}
    reasons: list[str] = []
    missing: list[str] = []
    compatible: list[str] = []
    incompatible: list[str] = []
    unknown: list[str] = []

    def check(name: str, status: str, reason: str) -> None:
        factors[name] = status
        (compatible if status == "compatible" else incompatible if status == "incompatible" else unknown).append(name) if status in {"compatible", "incompatible", "unknown"} else None
        if status in {"unknown", "not_assessed"}:
            missing.append(reason)
        if status == "incompatible":
            reasons.append(reason)

    method_pair = (_term_id(left_context.analytical_method), _term_id(right_context.analytical_method))
    reverse_pair = (method_pair[1], method_pair[0])
    explicit_method_rule = False
    if method_pair in rule_set.explicitly_incompatible_method_pairs or reverse_pair in rule_set.explicitly_incompatible_method_pairs:
        explicit_method_rule = True
        check("analytical_method", "incompatible", "the configured rule set marks this method pair incompatible")
    elif method_pair in rule_set.explicitly_compatible_method_pairs or reverse_pair in rule_set.explicitly_compatible_method_pairs:
        explicit_method_rule = True
        check("analytical_method", "compatible", "the configured rule set explicitly permits this method pair")
    elif method_pair[0] == method_pair[1] and method_pair[0] is not None:
        check("analytical_method", "unknown", "same method name is not sufficient without an explicit comparability rule")
    else:
        check("analytical_method", "not_assessed", "no method-pair rule is available")

    check("analyte", "compatible" if analyte.id else "unknown", "analyte identity is missing")
    check("unit", "compatible" if left_unit.id == right_unit.id else "unknown", "unit conversion or equivalence rule is missing")
    for name, left_value, right_value in (
        ("sample_preparation", left_context.sample_preparation, right_context.sample_preparation),
        ("drying", left_context.drying, right_context.drying),
        ("crushing", left_context.crushing, right_context.crushing),
        ("pulverization", left_context.pulverization, right_context.pulverization),
        ("split_method", left_context.split_method, right_context.split_method),
        ("digestion_method", left_context.digestion_method, right_context.digestion_method),
        ("matrix", left_performance.matrix if left_performance else None, right_performance.matrix if right_performance else None),
    ):
        left_id = _term_id(left_value) if isinstance(left_value, ControlledTerm) else left_value
        right_id = _term_id(right_value) if isinstance(right_value, ControlledTerm) else right_value
        check(name, "compatible" if left_id is not None and left_id == right_id else "unknown", f"{name} is missing or differs without a rule")

    for name, left_value, right_value in (
        ("detection_limit", left_performance.detection_limit if left_performance else None, right_performance.detection_limit if right_performance else None),
        ("quantification_limit", left_performance.quantification_limit if left_performance else None, right_performance.quantification_limit if right_performance else None),
        ("measurement_range", left_performance.measurement_range_min if left_performance else None, right_performance.measurement_range_min if right_performance else None),
    ):
        if left_value is None or right_value is None:
            check(name, "unknown", f"{name} is not available for both methods")
        else:
            check(name, "compatible" if left_value == right_value else "unknown", f"{name} differs and no equivalence rule was supplied")

    required_missing = [factor for factor in rule_set.required_factors if factors.get(factor) in {None, "unknown", "not_assessed"}]
    missing.extend(f"required factor not established: {factor}" for factor in required_missing)
    if incompatible:
        decision = "not_comparable"
        reason = "; ".join(reasons)
    elif not explicit_method_rule:
        decision = "not_assessed"
        reason = "no explicit method comparability rule is available"
    elif required_missing:
        decision = "insufficient_information"
        reason = "required comparability factors are unknown or not assessed"
    elif unknown:
        decision = "conditionally_comparable"
        reason = "explicit rule permits comparison but some non-required factors remain unknown"
    else:
        decision = "comparable"
        reason = "all required factors are compatible under the published rule set"
    return MethodComparabilityAssessment(
        assessment_id=assessment_id, project_id=project_id, analyte=analyte,
        left_method_context_id=left_context.method_context_id, right_method_context_id=right_context.method_context_id,
        left_unit=left_unit, right_unit=right_unit, rule_set_id=rule_set.rule_set_id, rule_set_version=rule_set.version,
        input_observation_set_ids=observation_set_ids or [], decision=decision, reason=reason,
        factor_statuses=factors, compatible_factors=compatible, incompatible_factors=incompatible,
        unknown_factors=unknown, limitations=["No result was merged or numerically transformed by this assessment"],
        missing_information=missing, provenance={"rule_set_source": rule_set.source},
    )
