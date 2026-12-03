"""
Versioning logic for project_scientific_profiles (Sprint 4 Part 1). Thin
domain adapter over app/common/versioning.py, exactly mirroring
app/memory/versioning.py and app/evidence/versioning.py -- approved
decision #7 means reuse, not reimplementation.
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
from app.scientific_profile.types import ProfileRecord

__all__ = [
    "VersionMismatchError", "CrossProjectSupersessionError", "SelfSupersessionError",
    "DuplicateSuccessorError", "MultipleHeadsError",
    "validate_new_version", "validate_no_duplicate_successor", "compute_current_profile",
]


def _adapt(p: ProfileRecord) -> VersionedRecord:
    return VersionedRecord(id=p.id, project_id=p.project_id, version=p.version, supersedes_id=p.supersedes_profile_id)


def validate_new_version(*, previous: ProfileRecord, new_id: str, new_project_id: str, new_version: int) -> None:
    _validate_new_version(previous=_adapt(previous), new_id=new_id, new_project_id=new_project_id, new_version=new_version)


def validate_no_duplicate_successor(*, existing_profiles: list[ProfileRecord], supersedes_profile_id: str) -> None:
    _validate_no_duplicate_successor(existing=[_adapt(p) for p in existing_profiles], supersedes_id=supersedes_profile_id)


def compute_current_profile(profiles: list[ProfileRecord]) -> ProfileRecord | None:
    by_id = {p.id: p for p in profiles}
    head = compute_head([_adapt(p) for p in profiles])
    if head is None:
        return None
    original = by_id[head.id]
    if original.status != "active":
        return None
    return original
