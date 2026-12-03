"""
Shared types for the validation engine.

Core principle (Sprint 2 Part 2 directive §1): GeoNerva never silently
"fixes" scientific source data. Every validator here is read-only with
respect to the source file/dataframe it's given -- it produces Finding
objects, never mutates its input.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Severity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True)
class Finding:
    """One validation_results row (see 0005_validation_foundation.sql)."""
    severity: Severity
    category: str
    rule_code: str
    message: str
    field_name: str | None = None
    row_number: int | None = None
    value_reference: str | None = None
    metadata: dict = field(default_factory=dict)


@dataclass
class ValidationRunResult:
    """One validation_runs row + its findings. `status` is derived from the
    worst severity present: error -> 'failed', warning -> 'warning',
    otherwise 'passed'. Never invented independently of the findings."""
    validation_type: str
    findings: list[Finding] = field(default_factory=list)
    profile: dict | None = None  # dataset profile, see profiling.py

    @property
    def status(self) -> str:
        if any(f.severity == Severity.ERROR for f in self.findings):
            return "failed"
        if any(f.severity == Severity.WARNING for f in self.findings):
            return "warning"
        return "passed"

    @property
    def summary(self) -> dict:
        counts = {"error": 0, "warning": 0, "info": 0}
        for f in self.findings:
            counts[f.severity.value] += 1
        return {"counts": counts, "status": self.status}
