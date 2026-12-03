"""
Conflict handling (Sprint 3 Part 3 directive B6). Pure validation only --
persistence is a plain INSERT into evidence_conflicts (0011); nothing here
decides which piece of conflicting evidence is "right". That determination
belongs to a future reasoning layer, explicitly out of scope for this Part.
"""
from __future__ import annotations


class SelfConflictError(ValueError):
    pass


def validate_conflict_pair(evidence_id_a: str, evidence_id_b: str) -> None:
    """Mirrors the DB's evidence_conflict_distinct_pair CHECK: an evidence
    row cannot be recorded as conflicting with itself."""
    if evidence_id_a == evidence_id_b:
        raise SelfConflictError("An evidence row cannot conflict with itself")
