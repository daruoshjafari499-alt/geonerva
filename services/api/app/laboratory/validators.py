"""Pure validators for laboratory contracts and canonical projections."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from .models import CanonicalAssayProjection, LaboratoryObservation, QAQCControl


def validate_observation_anchor(
    observation: LaboratoryObservation,
    *,
    canonical_sample_project_id: str,
    canonical_assay_project_id: str,
    canonical_assay_id: str,
    canonical_sample_id: str,
) -> None:
    if observation.canonical_sample_id != canonical_sample_id:
        raise ValueError("observation canonical sample does not match the assay sample")
    if observation.canonical_assay_result_id != canonical_assay_id:
        raise ValueError("observation must reference the supplied canonical assay exactly once")
    if observation.project_id != canonical_sample_project_id or observation.project_id != canonical_assay_project_id:
        raise ValueError("cross-project canonical reference is not allowed")


def validate_projection_match(observation: LaboratoryObservation, projection: CanonicalAssayProjection) -> None:
    if observation.canonical_assay_result_id != projection.canonical_assay_result_id:
        raise ValueError("projection is not anchored to the observation assay")


def validate_qualified_value(value_raw: str, value_numeric: Decimal | None, result_status: str) -> None:
    normalized = value_raw.strip().upper()
    qualified_tokens = ("BDL", "ND", "<", ">")
    if (normalized in {"BDL", "ND", "MISSING", "NOT REPORTED"} or normalized.startswith(qualified_tokens)) and value_numeric is not None:
        raise ValueError("qualified, censored, missing, and not-reported values must not be silently numeric")
    if result_status in {"missing", "not_reported", "below_detection", "above_quantification", "qualified"} and value_numeric is not None:
        raise ValueError("non-reportable result status requires a null numeric value")


def validate_qaqc_scope(control: QAQCControl, evaluation_scope: str, impact_ids: list[str]) -> None:
    if evaluation_scope not in {"analyte", "sample", "sample_set", "batch", "observation_set", "project"}:
        raise ValueError("invalid QA/QC impact scope")
    if not impact_ids:
        raise ValueError("QA/QC evaluation must identify its impact scope")
    if control.control_type in {"duplicate", "replicate"} and control.parent_canonical_sample_id == control.duplicate_canonical_sample_id:
        raise ValueError("parent and duplicate sample cannot be identical")


def validate_project_ids(project_ids: list[str]) -> None:
    if not project_ids or any(not p for p in project_ids) or len(set(project_ids)) != 1:
        raise ValueError("all related records must belong to one project")


def project_canonical_assay_projection(row: dict[str, Any]) -> CanonicalAssayProjection:
    """Create a response projection from Canonical Assay without copying it into Observation."""
    return CanonicalAssayProjection(
        canonical_assay_result_id=str(row["id"]),
        analyte=str(row["canonical_field"]),
        value_raw=str(row["value_raw"]),
        value_numeric=row.get("value_numeric"),
        unit=row.get("unit"),
        qualifier=row.get("censoring_type"),
    )
