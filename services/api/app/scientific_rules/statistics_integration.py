"""Prepare statistics inputs using explicit QA/QC and comparability policies."""
from __future__ import annotations

from typing import Any, Literal

from .models import RuleEvaluationResult


def prepare_statistics_input(
    records: list[dict[str, Any]],
    *,
    qaqc_evaluations: list[RuleEvaluationResult] | None = None,
    qaqc_failure_policy: Literal["retain_with_warning", "exclude", "block"] = "retain_with_warning",
    not_comparable_policy: Literal["separate", "exclude", "block"] = "separate",
) -> dict[str, Any]:
    evaluations = qaqc_evaluations or []
    warnings: list[str] = []
    limitations: list[str] = []
    excluded: list[dict[str, Any]] = []
    selected: list[dict[str, Any]] = []
    failed = [evaluation for evaluation in evaluations if evaluation.result_classification == "fail"]
    for record in records:
        sample_id = record.get("sample_id")
        analyte = record.get("analyte")
        applicable_failures = [evaluation for evaluation in failed if evaluation.impact_scope in {"project", "observation_set", "batch"} or sample_id in evaluation.impact_ids or analyte in evaluation.impact_ids]
        comparability = record.get("comparability_decision", "not_assessed")
        if comparability == "not_comparable":
            if not_comparable_policy == "block":
                raise ValueError("not-comparable input blocks statistics under the selected policy")
            if not_comparable_policy == "exclude":
                excluded.append({"record": record, "reason": "method comparability is explicitly not comparable"})
                continue
            warnings.append("not-comparable records were retained only in separate groups")
        if applicable_failures:
            if qaqc_failure_policy == "block":
                raise ValueError("QA/QC failure blocks statistics under the selected policy")
            if qaqc_failure_policy == "exclude":
                excluded.append({"record": record, "reason": "applicable QA/QC failure", "evaluation_ids": [e.evaluation_id for e in applicable_failures]})
                continue
            warnings.append("QA/QC failure retained with warning and impact scope")
        selected.append(record)
    limitations.extend(f"excluded record: {item['reason']}" for item in excluded)
    return {"records": selected, "warnings": sorted(set(warnings)), "limitations": limitations, "excluded_records": excluded}
