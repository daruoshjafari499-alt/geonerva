"""Code-backed registries for published scientific rule sets."""
from __future__ import annotations

from typing import Any

from .models import ComparabilityRuleSet, QAQCRuleSet, UnitConversionRule


class RuleSetRegistry:
    def __init__(self) -> None:
        self.qaqc: dict[tuple[str, str], QAQCRuleSet] = {}
        self.comparability: dict[tuple[str, str], ComparabilityRuleSet] = {}
        self.units: dict[tuple[str, str, str], UnitConversionRule] = {}

    def register_qaqc(self, rule_set: QAQCRuleSet) -> None:
        key = (rule_set.rule_set_id, rule_set.version)
        if key in self.qaqc:
            raise ValueError("QA/QC rule set version is immutable and already registered")
        self.qaqc[key] = rule_set

    def register_comparability(self, rule_set: ComparabilityRuleSet) -> None:
        key = (rule_set.rule_set_id, rule_set.version)
        if key in self.comparability:
            raise ValueError("comparability rule set version is immutable and already registered")
        self.comparability[key] = rule_set

    def register_unit(self, rule: UnitConversionRule) -> None:
        key = (rule.from_unit, rule.to_unit, rule.version)
        if key in self.units:
            raise ValueError("unit conversion version is immutable and already registered")
        self.units[key] = rule
