"""
Provenance link validation (Sprint 3 Part 2, extended Part 3). Thin domain
adapter over app/common/exactly_one.py -- mirrors the migration's
`memory_provenance_exactly_one_target` CHECK constraint (now 15 possible
targets since 0011 added evidence_id) so the API can reject a malformed
link request before ever reaching the database.
"""
from __future__ import annotations

from app.common.exactly_one import ExactlyOneFieldError, validate_exactly_one
from app.memory.types import PROVENANCE_TARGET_FIELDS

# Re-exported under the pre-existing name so callers/tests written against
# Part 2 don't need to change.
ProvenanceLinkTargetError = ExactlyOneFieldError


def validate_exactly_one_target(targets: dict[str, str | None]) -> str:
    return validate_exactly_one(targets, PROVENANCE_TARGET_FIELDS)


def requires_evidence(entry_type: str) -> bool:
    """A 'derived_fact' entry must have at least one provenance link
    (directive §5: derived facts must never enter Memory without
    evidence). Other entry types (project_note, observation,
    human_decision) may reasonably stand alone -- e.g. a general note."""
    return entry_type == "derived_fact"
