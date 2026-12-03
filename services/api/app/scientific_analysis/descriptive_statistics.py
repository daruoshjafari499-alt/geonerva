"""Deterministic descriptive statistics over Canonical Assay projections."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from math import sqrt
from typing import Any


@dataclass(frozen=True)
class StatsRecord:
    analyte: str
    unit: str | None
    method_context_id: str | None
    comparability_group: str | None
    value_numeric: Decimal | None
    result_status: str
    value_raw: str


def _quantile(sorted_values: list[Decimal], q: Decimal) -> Decimal | None:
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return sorted_values[0]
    position = (len(sorted_values) - 1) * q
    lower = int(position)
    upper = min(lower + 1, len(sorted_values) - 1)
    fraction = position - lower
    return sorted_values[lower] + (sorted_values[upper] - sorted_values[lower]) * fraction


def _decimal_or_none(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def compute_descriptive_statistics(records: list[dict[str, Any]], parameters: dict[str, Any]) -> dict[str, Any]:
    """Return stable JSON-compatible stats; no imputation or cross-method merging."""
    analyte_filter = parameters.get("analyte")
    unit_filter = parameters.get("unit")
    requested_percentiles = parameters.get("percentiles", [0.25, 0.5, 0.75])
    if not isinstance(requested_percentiles, list) or any(float(q) < 0 or float(q) > 1 for q in requested_percentiles):
        raise ValueError("percentiles must be a list of values between 0 and 1")

    selected = [r for r in records if (analyte_filter is None or r.get("analyte") == analyte_filter) and (unit_filter is None or r.get("unit") == unit_filter)]
    groups: dict[tuple[str, str | None, str | None, str | None], list[dict[str, Any]]] = {}
    for record in selected:
        key = (str(record.get("analyte", "")), record.get("unit"), record.get("method_context_id"), record.get("comparability_group"))
        groups.setdefault(key, []).append(record)

    output_groups: list[dict[str, Any]] = []
    for key in sorted(groups, key=lambda item: tuple("" if v is None else str(v) for v in item)):
        group_records = groups[key]
        numeric = sorted(v for v in (_decimal_or_none(r.get("value_numeric")) for r in group_records) if v is not None)
        qualified_count = sum(1 for r in group_records if r.get("result_status") in {"qualified", "below_detection", "above_quantification"} or r.get("value_numeric") is None and str(r.get("value_raw", "")).strip().startswith(("<", ">")))
        missing_count = sum(1 for r in group_records if r.get("result_status") in {"missing", "not_reported"} or r.get("value_raw") in (None, ""))
        warnings: list[str] = []
        limitations: list[str] = []
        if len({r.get("unit") for r in group_records}) > 1:
            warnings.append("unit mismatch prevented aggregation")
        if len(numeric) < 2:
            limitations.append("standard deviation and percentiles require at least two numeric values")
        mean = sum(numeric, Decimal(0)) / len(numeric) if numeric else None
        median = _quantile(numeric, Decimal("0.5"))
        stddev = None
        if len(numeric) >= 2 and mean is not None:
            variance = sum((v - mean) ** 2 for v in numeric) / (len(numeric) - 1)
            stddev = sqrt(float(variance))
        output_groups.append({
            "analyte": key[0], "unit": key[1], "method_context_id": key[2], "comparability_group": key[3],
            "count": len(group_records), "valid_numeric_count": len(numeric), "qualified_censored_count": qualified_count,
            "missing_count": missing_count, "mean": float(mean) if mean is not None else None,
            "median": float(median) if median is not None else None, "minimum": float(numeric[0]) if numeric else None,
            "maximum": float(numeric[-1]) if numeric else None, "standard_deviation": stddev,
            "percentiles": {str(q): (float(_quantile(numeric, Decimal(str(q)))) if _quantile(numeric, Decimal(str(q))) is not None else None) for q in requested_percentiles},
            "warnings": warnings, "limitations": limitations,
        })
    return {"groups": output_groups, "qualified_values_excluded_from_numeric": True}
