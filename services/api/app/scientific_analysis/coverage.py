"""Conservative sample coverage assessment; it reports data availability only."""
from __future__ import annotations

from typing import Any

from .models import SampleCoverageAssessment


def assess_sample_coverage(samples: list[dict[str, Any]], *, declared_domains: set[str] | None = None) -> SampleCoverageAssessment:
    total = len(samples)
    located = sum(1 for sample in samples if sample.get("has_coordinates") is True)
    missing = total - located
    missing_information: list[str] = []
    if missing:
        missing_information.append(f"{missing} sample(s) do not have declared coordinates")
    if not declared_domains:
        missing_information.append("No declared sampling domains were provided")
    else:
        observed_domains = {str(s["domain"]) for s in samples if s.get("domain") is not None}
        absent = sorted(declared_domains - observed_domains)
        if absent:
            missing_information.append("Declared domains without observed samples: " + ", ".join(absent))
    if total == 0:
        status = "insufficient"
    elif located == total and not missing_information:
        status = "complete"
    else:
        status = "partial"
    return SampleCoverageAssessment(
        status=status,
        sample_count=total,
        spatially_located_count=located,
        unlocated_count=missing,
        coverage_dimensions={
            "count_sufficiency": "not_assessed",
            "spatial_representation": "complete" if total and located == total else "limited",
            "domain_representation": "assessed" if declared_domains else "not_assessed",
        },
        missing_information=missing_information,
        limitations=["This is a data coverage assessment, not a mineralization or prospectivity conclusion."],
    )
