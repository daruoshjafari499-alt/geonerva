"""
Generic linear-lineage versioning logic (Sprint 3 Part 2 Phase A + Part 3
directive B12: "reuse Part 2's versioning" for Evidence rather than
reimplementing it).

Domain-agnostic on purpose: `project_memory_entries` (Part 2) and `evidence`
(Part 3) both need the exact same invariant -- a linear version chain
(V1 -> V2 -> V3, never branching), no self-supersession, no cross-project
supersession, deterministic "current head" computation. This module owns
that logic once; each domain's own versioning module (app/memory/versioning.py,
app/evidence/versioning.py) adapts its own record type to `VersionedRecord`
and re-exports these functions/exceptions under its own name for a stable,
domain-scoped import path.
"""
from __future__ import annotations

from dataclasses import dataclass


class VersionMismatchError(ValueError):
    pass


class CrossProjectSupersessionError(ValueError):
    pass


class SelfSupersessionError(ValueError):
    pass


class DuplicateSuccessorError(ValueError):
    """Mirrors a DB UNIQUE(supersedes_*) constraint: lineage must stay
    linear, so a predecessor can have at most one successor."""
    pass


class MultipleHeadsError(RuntimeError):
    """Raised when a lineage has more than one entry with no successor --
    should be structurally impossible given the DB's UNIQUE constraint.
    Indicates a data integrity problem, not a normal branch-selection case."""
    pass


@dataclass(frozen=True)
class VersionedRecord:
    """The minimal shape any domain's versioned entity must be adapted to
    for this module's functions. Domain-specific fields (status, entry_type,
    strength, ...) stay in the domain's own dataclass -- only the identity/
    lineage shape is generic here."""
    id: str
    project_id: str
    version: int
    supersedes_id: str | None = None


def validate_new_version(*, previous: VersionedRecord, new_id: str, new_project_id: str, new_version: int) -> None:
    """Raises if a proposed new record does not correctly supersede
    `previous`. Call this only when a supersedes-id is being set."""
    if new_id == previous.id:
        raise SelfSupersessionError("A record cannot supersede itself")
    if previous.project_id != new_project_id:
        raise CrossProjectSupersessionError(
            "Cannot supersede a record belonging to a different project"
        )
    if new_version != previous.version + 1:
        raise VersionMismatchError(
            f"version must be exactly one greater than the record it supersedes "
            f"(expected {previous.version + 1}, got {new_version})"
        )


def validate_no_duplicate_successor(*, existing: list[VersionedRecord], supersedes_id: str) -> None:
    """Pre-flight mirror of a DB UNIQUE(supersedes_*) constraint: raises if
    any record in `existing` already supersedes `supersedes_id`."""
    for e in existing:
        if e.supersedes_id == supersedes_id:
            raise DuplicateSuccessorError(
                f"Record {supersedes_id} already has a successor ({e.id}); lineage must stay linear"
            )


def compute_head(entities: list[VersionedRecord]) -> VersionedRecord | None:
    """Returns the one entity in `entities` that nothing else supersedes
    (the lineage head), or None for an empty list. Raises MultipleHeadsError
    if more than one such entity exists -- given the DB's UNIQUE constraint
    on the supersedes column, that should be structurally impossible, so
    finding it here means a genuine data-integrity problem, never a normal
    "pick the latest" case to paper over with a MAX(version) tiebreak.

    Does NOT interpret any domain-specific status field (active/retracted/
    disputed/invalidated/...) -- that interpretation is the caller's job,
    since it differs per domain.
    """
    if not entities:
        return None

    superseded_ids = {e.supersedes_id for e in entities if e.supersedes_id}
    heads = [e for e in entities if e.id not in superseded_ids]

    if not heads:
        return None  # malformed lineage (a cycle or all entries superseded) -- shouldn't happen given DB triggers

    if len(heads) > 1:
        raise MultipleHeadsError(
            f"Lineage has {len(heads)} entries with no successor (ids: {[h.id for h in heads]}); "
            "this violates the linear-lineage invariant the DB is supposed to enforce. "
            "Data integrity issue, not a normal 'pick the latest' case."
        )

    return heads[0]
