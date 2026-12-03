"""
Versioning logic for project_memory_entries (Sprint 3 Part 2, hardened
Phase A). Thin domain adapter over app/common/versioning.py -- the actual
linear-lineage logic lives there once and is reused (not reimplemented) by
Sprint 3 Part 3's Evidence layer too (directive B12: "reuse Part 2's
versioning"). This module exists so callers can keep importing
domain-scoped names (`MemoryEntryRecord`-flavored functions and exceptions)
without needing to know about the shared implementation underneath.

Core rule (directive §9, hardened by Phase A): no UPDATE ever corrects a
fact, and lineage is strictly LINEAR (V1 -> V2 -> V3, never branching) --
enforced at the DB layer by `project_memory_one_successor` UNIQUE and
`project_memory_no_self_supersede` CHECK (0010_project_memory_and_provenance.sql).
"Current" is computed, never stored as a mutable flag.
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
from app.memory.types import MemoryEntryRecord

__all__ = [
    "VersionMismatchError", "CrossProjectSupersessionError", "SelfSupersessionError",
    "DuplicateSuccessorError", "MultipleHeadsError",
    "validate_new_version", "validate_no_duplicate_successor", "compute_current_entry",
]


def _adapt(e: MemoryEntryRecord) -> VersionedRecord:
    return VersionedRecord(id=e.id, project_id=e.project_id, version=e.version, supersedes_id=e.supersedes_entry_id)


def validate_new_version(*, previous: MemoryEntryRecord, new_id: str, new_project_id: str, new_version: int) -> None:
    _validate_new_version(previous=_adapt(previous), new_id=new_id, new_project_id=new_project_id, new_version=new_version)


def validate_no_duplicate_successor(*, existing_entries: list[MemoryEntryRecord], supersedes_entry_id: str) -> None:
    _validate_no_duplicate_successor(existing=[_adapt(e) for e in existing_entries], supersedes_id=supersedes_entry_id)


def compute_current_entry(entries: list[MemoryEntryRecord]) -> MemoryEntryRecord | None:
    """Domain-specific status interpretation lives here (not in the shared
    module): a memory entry's lineage head is "current" only if its own
    status is 'active' -- 'retracted' means no current fact exists for this
    lineage, even though the row itself is (as always) never deleted."""
    by_id = {e.id: e for e in entries}
    head = compute_head([_adapt(e) for e in entries])
    if head is None:
        return None
    original = by_id[head.id]
    if original.status != "active":
        return None
    return original
