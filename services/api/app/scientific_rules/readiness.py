"""Algorithm-specific readiness assessment; absence is not silently treated as failure."""
from __future__ import annotations

from .models import ScientificReadinessInput, ScientificReadinessResult


def assess_scientific_readiness(input_data: ScientificReadinessInput) -> ScientificReadinessResult:
    reasons: list[str] = []
    warnings: list[str] = []
    missing: list[str] = []
    limitations: list[str] = []
    blocking: list[str] = []
    blocking_evaluation_ids: list[str] = []

    if not input_data.has_canonical_assays:
        blocking.append("no Canonical Assay Results are available")
    if not input_data.mapping_materialization_valid:
        blocking.append("mapping or materialization validity is not established")
    if not input_data.has_method_context:
        missing.append("Method Context")
    if input_data.method_performance_status == "missing":
        missing.append("Analyte Method Performance")
    elif input_data.method_performance_status == "not_assessed":
        warnings.append("Analyte Method Performance has not been assessed")
    if input_data.unit_consistency == "inconsistent":
        blocking.append("input units are inconsistent and no valid conversion policy was supplied")
    elif input_data.unit_consistency == "not_assessed":
        missing.append("unit consistency assessment")
    if input_data.method_comparability == "not_comparable":
        blocking.append("method comparability is explicitly not comparable")
    elif input_data.method_comparability in {"not_assessed", "conditionally_comparable"}:
        warnings.append("method comparability is not fully established")
    if input_data.sample_information_status == "limited":
        limitations.append("sample information is limited")
    elif input_data.sample_information_status == "not_assessed":
        missing.append("sample information assessment")
    if input_data.spatial_information_required and not input_data.spatial_information_available:
        blocking.append("the selected algorithm requires spatial information that is unavailable")
    for evaluation in input_data.qaqc_results:
        if evaluation.result_classification == "fail":
            if input_data.allow_qaqc_failures:
                warnings.append(f"QA/QC failure {evaluation.evaluation_id} is retained with its declared impact scope")
            else:
                blocking.append(f"QA/QC failure {evaluation.evaluation_id} blocks this algorithm under its policy")
                blocking.append(f"impact scope: {evaluation.impact_scope} / {','.join(evaluation.impact_ids)}")
                blocking_evaluation_ids.append(evaluation.evaluation_id)
        elif evaluation.result_classification in {"warning", "insufficient_data", "not_assessed"}:
            if evaluation.result_classification == "warning" and input_data.allow_qaqc_warnings:
                warnings.append(f"QA/QC warning {evaluation.evaluation_id} retained")
            else:
                missing.extend(evaluation.missing_information)
                limitations.extend(evaluation.scientific_limitations)
    if input_data.qualified_or_censored_count:
        limitations.append(f"{input_data.qualified_or_censored_count} qualified/censored result(s) require explicit handling")
    if blocking:
        status = "blocked"
        reasons = blocking[:]
    elif warnings or missing or limitations:
        status = "ready_with_limitations"
        reasons = ["required inputs are present but limitations or unresolved information remain"]
    else:
        status = "ready"
        reasons = ["required inputs and policy checks are satisfied"]
    return ScientificReadinessResult(
        project_id=input_data.project_id, observation_set_id=input_data.observation_set_id,
        algorithm_id=input_data.algorithm_id, status=status, reasons=reasons,
        warnings=warnings, missing_information=missing, scientific_limitations=limitations,
        blocking_evaluation_ids=blocking_evaluation_ids,
        provenance={"algorithm_policy": input_data.algorithm_id},
    )
