"""Types and vocabularies for Sprint 4 Part 2 -- Target Intelligence.

DRAFT (migration 0014 is not applied anywhere). Vocabularies mirror the
CHECK constraints in 0014_target_intelligence_foundation.sql and are
PROVISIONAL until ADR-0021 decision D3 is approved.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

TARGET_LEVELS = {"zone", "target"}
ORIGIN_TYPES = {"human_defined", "imported"}
LIFECYCLE_STATES = ("candidate", "under_review", "prioritized", "deferred", "rejected", "withdrawn")
STANCES = {"supports", "contradicts", "neutral"}
EVIDENCE_DOMAINS = (
    "geological_mapping", "lithology_stratigraphy", "structural_geology", "geochemistry",
    "geophysics", "drilling", "field_observation", "remote_sensing", "known_occurrence",
    "external_analysis", "other",
)


@dataclass(frozen=True)
class TargetVersionRecord:
    id: str
    target_id: str
    project_id: str
    version: int
    created_at: datetime
    supersedes_version_id: str | None = None
    name: str = ""
    spatial_object_id: str | None = None          # None = geometry NOT DEFINED (not "no geometry exists")
    positional_uncertainty_m: float | None = None  # None = NOT ESTABLISHED (never 0)
    positional_uncertainty_basis: str | None = None


@dataclass(frozen=True)
class LifecycleEvent:
    target_id: str
    seq: int
    from_state: str | None
    to_state: str
    reason: str
    created_at: datetime


@dataclass(frozen=True)
class LinkRecord:
    id: str
    target_id: str
    evidence_id: str
    project_id: str
    evidence_domain: str
    stance: str
    stance_reason: str
    version: int
    created_at: datetime
    supersedes_link_id: str | None = None


@dataclass(frozen=True)
class EvidenceInfo:
    """What the projections need to know about one evidence row. The caller
    (API layer) fills this from `evidence`, `evidence_conflicts` and the
    latest `uncertainty_assessments` row."""
    evidence_id: str
    strength: str                       # strong | moderate | weak | unknown
    status: str                         # active | superseded | disputed | invalidated
    has_conflict: bool = False
    latest_uncertainty_state: str | None = None  # None = no assessment exists at all
    validation_status: str | None = None         # passed | warnings | failed ; None = not recorded
