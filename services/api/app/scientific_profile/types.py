"""Types for Sprint 4 Part 1 -- Project Scientific Profile & Scientific
Context Foundation."""
from __future__ import annotations

from dataclasses import dataclass

# Reused directly from evidence.types (Sprint 3 Part 3) rather than
# redefined -- Knowledge state IS uncertainty state; this Part does not
# invent a second taxonomy for the same concept (per approved decision #3).
from app.evidence.types import UNCERTAINTY_STATES as KNOWLEDGE_STATES  # noqa: F401

PROFILE_STATUSES = {"active", "superseded"}

INVENTORY_CATEGORIES = (
    "document_count", "dataset_count", "sample_count", "assay_result_count",
    "coordinate_count", "spatialized_coordinate_count", "drillhole_count",
    "drillhole_interval_count", "spatial_object_count", "evidence_count",
    "evidence_conflict_count", "memory_entry_count", "uncertainty_assessment_count",
)


@dataclass(frozen=True)
class ProfileRecord:
    id: str
    project_id: str
    version: int
    status: str
    supersedes_profile_id: str | None = None


@dataclass(frozen=True)
class KnowledgeItem:
    evidence_id: str
    statement: str
    state: str
    reason: str
