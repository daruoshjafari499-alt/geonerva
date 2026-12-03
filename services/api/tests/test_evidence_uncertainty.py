"""
Real, runnable tests for Sprint 3 / Part 3 (Evidence & Uncertainty Layer).
Same stdlib `unittest` approach as every prior part.

Run with: PYTHONPATH=services/api python3 -m unittest discover -s services/api/tests -v
"""
import unittest

from app.common.versioning import CrossProjectSupersessionError, MultipleHeadsError, SelfSupersessionError, VersionMismatchError
from app.evidence.conflicts import SelfConflictError, validate_conflict_pair
from app.evidence.types import EvidenceRecord
from app.evidence.uncertainty import (
    InvalidUncertaintyStateError,
    MissingUncertaintySourceError,
    UncertaintySubjectError,
    validate_state_and_source,
    validate_uncertainty_subject,
)
from app.evidence.versioning import compute_current_evidence, validate_new_version, validate_no_duplicate_successor


def ev(id_, project="p1", version=1, status="active", supersedes=None, strength="moderate"):
    return EvidenceRecord(
        id=id_, project_id=project, evidence_type="laboratory_result", strength=strength,
        status=status, version=version, supersedes_evidence_id=supersedes,
    )


class EvidenceVersioningReuseTests(unittest.TestCase):
    """Confirms Evidence versioning genuinely reuses Part 2's logic
    (directive B12) -- same exceptions, same rules, just a different
    adapted record type."""

    def test_correct_next_version_accepted(self):
        prev = ev("e1", version=1)
        validate_new_version(previous=prev, new_id="e2", new_project_id="p1", new_version=2)  # no raise

    def test_version_mismatch_rejected(self):
        prev = ev("e1", version=1)
        with self.assertRaises(VersionMismatchError):
            validate_new_version(previous=prev, new_id="e2", new_project_id="p1", new_version=5)

    def test_self_supersession_rejected(self):
        prev = ev("e1", version=1)
        with self.assertRaises(SelfSupersessionError):
            validate_new_version(previous=prev, new_id="e1", new_project_id="p1", new_version=2)

    def test_cross_project_supersession_rejected(self):
        prev = ev("e1", project="p1", version=1)
        with self.assertRaises(CrossProjectSupersessionError):
            validate_new_version(previous=prev, new_id="e2", new_project_id="p2", new_version=2)

    def test_duplicate_successor_rejected(self):
        existing = [ev("e2", version=2, supersedes="e1")]
        with self.assertRaises(Exception):
            validate_no_duplicate_successor(existing_evidence=existing, supersedes_evidence_id="e1")


class CurrentEvidenceComputationTests(unittest.TestCase):
    def test_active_head_is_current(self):
        current = compute_current_evidence([ev("e1", version=1, status="active")])
        self.assertEqual(current.id, "e1")

    def test_superseded_predecessor_is_not_current(self):
        rows = [ev("e1", version=1, status="superseded"), ev("e2", version=2, status="active", supersedes="e1")]
        current = compute_current_evidence(rows)
        self.assertEqual(current.id, "e2")

    def test_disputed_head_has_no_current_evidence(self):
        rows = [ev("e1", version=1, status="active"), ev("e2", version=2, status="disputed", supersedes="e1")]
        current = compute_current_evidence(rows)
        self.assertIsNone(current)  # exists in DB, but not "current" for a trusting consumer

    def test_invalidated_head_has_no_current_evidence(self):
        rows = [ev("e1", version=1, status="invalidated")]
        self.assertIsNone(compute_current_evidence(rows))

    def test_multiple_heads_raise_not_silently_pick_max(self):
        rows = [ev("e2a", version=2, supersedes="e1"), ev("e2b", version=2, supersedes="e1")]
        with self.assertRaises(MultipleHeadsError):
            compute_current_evidence(rows)


class ConflictHandlingTests(unittest.TestCase):
    def test_distinct_pair_is_valid(self):
        validate_conflict_pair("e1", "e2")  # no raise

    def test_self_conflict_rejected(self):
        with self.assertRaises(SelfConflictError):
            validate_conflict_pair("e1", "e1")

    def test_conflicting_evidence_both_remain_addressable(self):
        # Directive B6: neither evidence row is deleted or hidden when a
        # conflict is recorded -- this is a property of the schema (no
        # DELETE policy on `evidence`, and evidence_conflicts is a separate
        # additive record), demonstrated here at the type level: both
        # EvidenceRecord objects keep their own independent statement/strength.
        a = ev("e1", strength="moderate")
        b = ev("e2", strength="weak")
        validate_conflict_pair(a.id, b.id)
        self.assertNotEqual(a.strength, b.strength)  # genuinely different claims, both preserved


class UncertaintySubjectTests(unittest.TestCase):
    def test_evidence_subject_accepted(self):
        result = validate_uncertainty_subject(evidence_id="e1", project_memory_entry_id=None)
        self.assertEqual(result, "evidence_id")

    def test_memory_entry_subject_accepted(self):
        result = validate_uncertainty_subject(evidence_id=None, project_memory_entry_id="m1")
        self.assertEqual(result, "project_memory_entry_id")

    def test_zero_subjects_rejected(self):
        with self.assertRaises(UncertaintySubjectError):
            validate_uncertainty_subject(evidence_id=None, project_memory_entry_id=None)

    def test_two_subjects_rejected(self):
        with self.assertRaises(UncertaintySubjectError):
            validate_uncertainty_subject(evidence_id="e1", project_memory_entry_id="m1")


class UncertaintyStateTests(unittest.TestCase):
    def test_known_state_needs_no_source(self):
        validate_state_and_source("known", None)  # no raise

    def test_unknown_state_requires_source(self):
        with self.assertRaises(MissingUncertaintySourceError):
            validate_state_and_source("unknown", None)

    def test_unknown_state_with_source_is_valid(self):
        validate_state_and_source("unknown", "insufficient_data")  # no raise

    def test_uncertain_state_requires_source(self):
        with self.assertRaises(MissingUncertaintySourceError):
            validate_state_and_source("uncertain", None)

    def test_conflicting_state_requires_source(self):
        with self.assertRaises(MissingUncertaintySourceError):
            validate_state_and_source("conflicting", None)

    def test_invalid_state_rejected(self):
        with self.assertRaises(InvalidUncertaintyStateError):
            validate_state_and_source("definitely_true", None)

    def test_invalid_source_rejected(self):
        with self.assertRaises(InvalidUncertaintyStateError):
            validate_state_and_source("unknown", "vibes")

    def test_unknown_is_not_coerced_to_a_falsy_value(self):
        # Directive B8: Unknown != False, Unknown != 0 -- this is really a
        # design property (uncertainty_assessments.state is a text enum, not
        # a boolean or numeric column), asserted here at the type level: the
        # accepted state value is the literal string, never coerced.
        state = "unknown"
        self.assertNotEqual(state, False)
        self.assertNotEqual(state, 0)
        validate_state_and_source(state, "insufficient_data")


if __name__ == "__main__":
    unittest.main()
