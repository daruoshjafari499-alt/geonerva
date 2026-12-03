"""
Knowledge classification (Sprint 4 Part 1, approved decisions #1-#3). NOT a
new storage table -- `evidence`, `evidence_conflicts`, and
`uncertainty_assessments` (Sprint 3 Part 3) already constitute the known/
unknown/uncertain/conflicting model. This module is a deterministic,
DB-free PROJECTION over records the caller has already fetched: no LLM, no
probability, no external call, same input always produces the same output.

Reuses `app.evidence.versioning.compute_current_evidence` to find each
lineage's head, rather than re-implementing "what is the current version of
this evidence" a third time (Part 2 and Part 3 already each adapted the one
shared implementation in app/common/versioning.py).
"""
from __future__ import annotations

from app.evidence.types import EvidenceRecord
from app.scientific_profile.types import KnowledgeItem


def classify_knowledge_state(
    *, head: EvidenceRecord, has_conflict: bool, latest_uncertainty_state: str | None
) -> str | None:
    """Returns one of app.scientific_profile.types.KNOWLEDGE_STATES, or None
    if this evidence lineage's current head has been invalidated (retracted
    -- no longer a current knowledge item at all, though the row itself is
    never deleted and remains queryable directly from `evidence`).

    `head` must already be the lineage's CURRENT record (e.g. from
    app.evidence.versioning.compute_current_evidence applied to the full
    lineage) -- this function does not walk lineage itself.
    """
    if head.status == "invalidated":
        return None

    if head.status == "disputed" or has_conflict:
        return "conflicting"

    if latest_uncertainty_state is None:
        # No uncertainty_assessments row exists at all for this evidence --
        # "nobody has assessed this yet" is NOT the same fact as "this was
        # assessed and confirmed known" (semantic contract: NOT_ASSESSED !=
        # KNOWN). Previously this fell through to 'known', which was a real
        # bug: absence of an assessment was being treated as a positive
        # certainty signal. Fixed per explicit approval (Sprint 4 Part 1 Task 2).
        return "not_assessed"

    if latest_uncertainty_state in ("unknown", "uncertain", "conflicting", "not_assessed"):
        return latest_uncertainty_state

    # Only remaining case: an explicit uncertainty_assessments row exists
    # AND its state is literally 'known'.
    assert latest_uncertainty_state == "known"
    return "known"


def build_knowledge_item(
    *, head: EvidenceRecord, has_conflict: bool, latest_uncertainty_state: str | None
) -> KnowledgeItem | None:
    state = classify_knowledge_state(head=head, has_conflict=has_conflict, latest_uncertainty_state=latest_uncertainty_state)
    if state is None:
        return None

    reason_by_state = {
        "known": "Active evidence, no recorded conflict or unresolved uncertainty.",
        "conflicting": "This evidence is disputed or has a recorded conflict with other evidence.",
        "unknown": "An uncertainty assessment explicitly marks this as unknown.",
        "uncertain": "An uncertainty assessment explicitly marks this as uncertain.",
        "not_assessed": "No explicit uncertainty determination has been made for this evidence yet.",
    }
    return KnowledgeItem(
        evidence_id=head.id,
        statement="",
        state=state,
        reason=reason_by_state[state],
    )


def find_lineage_root(records: dict[str, EvidenceRecord], start: EvidenceRecord) -> str:
    """Walks `start`'s supersedes_evidence_id chain to find its lineage
    root's id. Extracted from app/routers/scientific_profile.py::get_knowledge
    (Final Repair review) so the pure walking logic can be unit-tested
    without importing the FastAPI router.

    Terminates on every input: a dangling reference (supersedes_evidence_id
    pointing at an id not present in `records`) or a cycle both stop the
    walk instead of spinning forever -- the original inline loop in the
    router could hang on either, a latent robustness defect even though the
    DB's own provenance trigger makes both unlikely in practice.
    """
    root = start.id
    cursor = start
    visited = {cursor.id}
    while cursor.supersedes_evidence_id and cursor.supersedes_evidence_id not in visited:
        next_cursor = records.get(cursor.supersedes_evidence_id)
        if next_cursor is None:
            break
        visited.add(next_cursor.id)
        cursor = next_cursor
        root = cursor.id
    return root
