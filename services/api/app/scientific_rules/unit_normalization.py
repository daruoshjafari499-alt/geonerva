"""Explicit unit conversions; no implicit unit or method equivalence."""
from __future__ import annotations

from decimal import Decimal

from .models import UnitConversionRule


def normalize_unit(value: Decimal, *, from_unit: str, to_unit: str, quantity_kind: str, rule: UnitConversionRule) -> dict:
    if rule.from_unit != from_unit or rule.to_unit != to_unit or rule.quantity_kind != quantity_kind:
        raise ValueError("unit conversion rule does not match the requested quantity")
    standardized = value * rule.factor
    return {
        "value_raw_numeric": value,
        "unit_raw": from_unit,
        "value_standardized": standardized,
        "unit_standardized": to_unit,
        "conversion_id": rule.conversion_id,
        "conversion_version": rule.version,
        "source": rule.source,
        "provenance": {"quantity_kind": quantity_kind, "factor": rule.factor},
    }
