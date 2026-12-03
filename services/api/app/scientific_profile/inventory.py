"""
Data inventory labeling (Sprint 4 Part 1). Pure, DB-free: a zero count
becomes "no data is currently AVAILABLE in the project", never "no
<activity> occurred". Establishing the latter requires an explicit
Evidence record, which this module never fabricates.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.scientific_profile.types import INVENTORY_CATEGORIES

_CATEGORY_LABELS = {
    "document_count": "document",
    "dataset_count": "dataset",
    "sample_count": "sample",
    "assay_result_count": "assay result",
    "coordinate_count": "coordinate",
    "spatialized_coordinate_count": "spatialized coordinate",
    "drillhole_count": "drillhole",
    "drillhole_interval_count": "drillhole interval",
    "spatial_object_count": "spatial object",
    "evidence_count": "evidence",
    "evidence_conflict_count": "evidence conflict",
    "memory_entry_count": "project memory",
    "uncertainty_assessment_count": "uncertainty assessment",
}


@dataclass(frozen=True)
class InventoryCategoryResult:
    category: str
    count: int
    availability: str
    note: str | None


def describe_inventory(counts: dict[str, int]) -> dict[str, InventoryCategoryResult]:
    missing = set(INVENTORY_CATEGORIES) - set(counts)
    unknown = set(counts) - set(INVENTORY_CATEGORIES)
    if missing:
        raise KeyError(f"Missing inventory categories: {sorted(missing)}")
    if unknown:
        raise KeyError(f"Unrecognized inventory categories: {sorted(unknown)}")

    results: dict[str, InventoryCategoryResult] = {}
    for category, count in counts.items():
        if count > 0:
            results[category] = InventoryCategoryResult(
                category=category, count=count, availability="data_recorded", note=None,
            )
        else:
            label = _CATEGORY_LABELS[category]
            results[category] = InventoryCategoryResult(
                category=category, count=0, availability="no_data_recorded",
                note=(
                    f"No {label} data is currently available in the project data. "
                    "This does not establish that no corresponding activity occurred -- "
                    "an explicit Evidence record would be required for that claim."
                ),
            )
    return results
