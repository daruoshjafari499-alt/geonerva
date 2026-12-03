"""Types for Sprint 3 Part 3 -- Evidence & Uncertainty Layer."""
from __future__ import annotations

from dataclasses import dataclass

EVIDENCE_TYPES = {
    "direct_measurement", "laboratory_result", "geological_observation",
    "geophysical_observation", "remote_sensing_observation", "historical_record",
    "human_verified", "derived_from_data", "external_reference",
}

STRENGTH_LEVELS = {"strong", "moderate", "weak", "unknown"}
EVIDENCE_STATUSES = {"active", "superseded", "disputed", "invalidated"}

UNCERTAINTY_STATES = {"known", "unknown", "uncertain", "conflicting", "not_assessed"}
UNCERTAINTY_SOURCES = {
    "insufficient_data", "conflicting_data", "low_quality_source", "unresolved_mapping",
    "unresolved_validation", "sparse_sampling", "unverified_interpretation",
}

# evidence_provenance_links has the exact same 14 pipeline-stage targets as
# memory_provenance_links did BEFORE 0011 added evidence_id to that one --
# evidence itself is never a target of its own provenance links (no
# evidence-cites-evidence relationship; see evidence_conflicts for the one
# evidence-to-evidence relationship that does exist). Reused directly from
# app.memory.types rather than redefined, since the two lists are the same
# 14 entries by construction (see 0011's migration comment).
from app.memory.types import PROVENANCE_TARGET_FIELDS as _MEMORY_TARGETS

EVIDENCE_PROVENANCE_TARGET_FIELDS = tuple(f for f in _MEMORY_TARGETS if f != "evidence_id")


@dataclass(frozen=True)
class EvidenceRecord:
    """One `evidence` row, as read from the DB (or constructed in a test)."""
    id: str
    project_id: str
    evidence_type: str
    strength: str
    status: str
    version: int
    supersedes_evidence_id: str | None = None
