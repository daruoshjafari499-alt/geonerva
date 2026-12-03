"""
Versioning logic for `evidence` (Sprint 3 Part 3). Thin domain adapter over
app/common/versioning.py, exactly mirroring app/memory/versioning.py's
pattern -- directive B12 explicitly asks to reuse Part 2's versioning
rather than reimplement it, and this is that reuse: the actual linear-
lineage logic lives in one place (app/common/versioning.py) and both
project_memory_entries and evidence adapt to it.
"""
from __future__ import annotations

from app.common.versioning import (
    CrossProjectSupersessionError,
    DuplicateSuccessorError,
    MultipleHeadsError,
    SelfSupersessionError,
    VersionMismatchError,
    VersionedRecord,
    compute_head,
    validate_new_version as _validate_new_version,
    validate_no_duplicate_successor as _validate_no_duplicate_successor,
)
from app.evidence.types import EvidenceRecord

__all__ = [
    "VersionMismatchError", "CrossProjectSupersessionError", "SelfSupersessionError",
    "DuplicateSuccessorError", "MultipleHeadsError",
    "validate_new_version", "validate_no_duplicate_successor", "compute_current_evidence",
]


def _adapt(e: EvidenceRecord) -> VersionedRecord:
    return VersionedRecord(id=e.id, project_id=e.project_id, version=e.version, supersedes_id=e.supersedes_evidence_id)


def validate_new_version(*, previous: EvidenceRecord, new_id: str, new_project_id: str, new_version: int) -> None:
    _validate_new_version(previous=_adapt(previous), new_id=new_id, new_project_id=new_project_id, new_version=new_version)


def validate_no_duplicate_successor(*, existing_evidence: list[EvidenceRecord], supersedes_evidence_id: str) -> None:
    _validate_no_duplicate_successor(existing=[_adapt(e) for e in existing_evidence], supersedes_id=supersedes_evidence_id)


# Statuses that mean "this is not the trustworthy current state", distinct
# from Memory's simpler active/retracted -- Evidence's own domain-specific
# interpretation of the generic lineage head, same pattern as
# app.memory.versioning.compute_current_entry.
_NOT_CURRENT_STATUSES = {"superseded", "disputed", "invalidated"}


def compute_current_evidence(evidence_rows: list[EvidenceRecord]) -> EvidenceRecord | None:
    """Returns the lineage head, provided its own status is 'active'.
    'disputed'/'invalidated' heads are returned as None here -- they exist
    and remain queryable directly (nothing is deleted), but they don't
    count as a trustworthy "current" state for a consumer that just wants
    the current answer. A caller that specifically wants to review disputed
    evidence should query `evidence` directly, not this function."""
    by_id = {e.id: e for e in evidence_rows}
    head = compute_head([_adapt(e) for e in evidence_rows])
    if head is None:
        return None
    original = by_id[head.id]
    if original.status in _NOT_CURRENT_STATUSES:
        return None
    return original
