"""
Real, runnable tests for Sprint 3 / Part 2 (Project Memory & Provenance
Graph Foundation). Same stdlib `unittest` approach as every prior part.

Run with: PYTHONPATH=services/api python3 -m unittest discover -s services/api/tests -v
"""
import unittest

from app.memory.provenance import ProvenanceLinkTargetError, requires_evidence, validate_exactly_one_target
from app.memory.types import MemoryEntryRecord
from app.memory.versioning import (
    CrossProjectSupersessionError,
    DuplicateSuccessorError,
    MultipleHeadsError,
    SelfSupersessionError,
    VersionMismatchError,
    compute_current_entry,
    validate_new_version,
    validate_no_duplicate_successor,
)


def entry(id_, project="p1", version=1, status="active", supersedes=None):
    return MemoryEntryRecord(id=id_, project_id=project, entry_type="project_note", version=version, status=status, supersedes_entry_id=supersedes)


class VersioningRulesTests(unittest.TestCase):
    def test_correct_next_version_is_accepted(self):
        prev = entry("e1", version=1)
        validate_new_version(previous=prev, new_id="e2", new_project_id="p1", new_version=2)  # should not raise

    def test_skipping_a_version_number_is_rejected(self):
        prev = entry("e1", version=1)
        with self.assertRaises(VersionMismatchError):
            validate_new_version(previous=prev, new_id="e2", new_project_id="p1", new_version=3)

    def test_repeating_the_same_version_number_is_rejected(self):
        prev = entry("e1", version=2)
        with self.assertRaises(VersionMismatchError):
            validate_new_version(previous=prev, new_id="e2", new_project_id="p1", new_version=2)

    def test_cross_project_supersession_is_rejected(self):
        prev = entry("e1", project="p1", version=1)
        with self.assertRaises(CrossProjectSupersessionError):
            validate_new_version(previous=prev, new_id="e2", new_project_id="p2", new_version=2)

    def test_self_supersession_is_rejected(self):
        # Phase A hardening (A3): an entry cannot supersede itself.
        prev = entry("e1", version=1)
        with self.assertRaises(SelfSupersessionError):
            validate_new_version(previous=prev, new_id="e1", new_project_id="p1", new_version=2)

    def test_duplicate_successor_is_rejected(self):
        # Phase A hardening (A1): lineage must be linear -- V1 cannot have
        # two successors (V2A, V2B).
        existing = [entry("e2", version=2, supersedes="e1")]
        with self.assertRaises(DuplicateSuccessorError):
            validate_no_duplicate_successor(existing_entries=existing, supersedes_entry_id="e1")

    def test_no_duplicate_successor_when_lineage_is_linear(self):
        existing = [entry("e2", version=2, supersedes="e1")]
        validate_no_duplicate_successor(existing_entries=existing, supersedes_entry_id="e2")  # e2 has no successor yet -- fine


class CurrentEntryComputationTests(unittest.TestCase):
    def test_single_entry_no_supersession_is_current(self):
        entries = [entry("e1", version=1)]
        current = compute_current_entry(entries)
        self.assertEqual(current.id, "e1")

    def test_superseded_entry_is_not_current(self):
        # e1 -> superseded by e2. Both rows still exist (immutable), but
        # only e2 is "current" per the read-time computation.
        entries = [entry("e1", version=1), entry("e2", version=2, supersedes="e1")]
        current = compute_current_entry(entries)
        self.assertEqual(current.id, "e2")

    def test_multi_hop_lineage_latest_wins(self):
        entries = [
            entry("e1", version=1),
            entry("e2", version=2, supersedes="e1"),
            entry("e3", version=3, supersedes="e2"),
        ]
        current = compute_current_entry(entries)
        self.assertEqual(current.id, "e3")
        # All three rows are still present in the input -- nothing was
        # discarded to compute this; that's the caller's (DB's) job to
        # never delete, and this function's job to never assume deletion.
        self.assertEqual(len(entries), 3)

    def test_retracted_head_has_no_current_entry(self):
        entries = [entry("e1", version=1), entry("e2", version=2, supersedes="e1", status="retracted")]
        current = compute_current_entry(entries)
        self.assertIsNone(current)

    def test_empty_lineage_returns_none(self):
        self.assertIsNone(compute_current_entry([]))

    def test_order_of_input_list_does_not_matter(self):
        entries = [
            entry("e3", version=3, supersedes="e2"),
            entry("e1", version=1),
            entry("e2", version=2, supersedes="e1"),
        ]
        current = compute_current_entry(entries)
        self.assertEqual(current.id, "e3")

    def test_deterministic_current_never_uses_max_version_tiebreak(self):
        # Phase A hardening (A2): if a lineage somehow HAS two heads (should
        # be structurally impossible given the DB's UNIQUE constraint), this
        # must raise loudly rather than silently pick the higher version --
        # that silent-max-version behavior is exactly what was removed.
        entries = [entry("e2a", version=2, supersedes="e1"), entry("e2b", version=2, supersedes="e1")]
        with self.assertRaises(MultipleHeadsError):
            compute_current_entry(entries)


class ProvenanceLinkTargetTests(unittest.TestCase):
    def test_exactly_one_target_is_accepted(self):
        result = validate_exactly_one_target({"dataset_id": "d1"})
        self.assertEqual(result, "dataset_id")

    def test_zero_targets_is_rejected(self):
        with self.assertRaises(ProvenanceLinkTargetError):
            validate_exactly_one_target({})

    def test_two_targets_is_rejected(self):
        with self.assertRaises(ProvenanceLinkTargetError):
            validate_exactly_one_target({"dataset_id": "d1", "document_id": "doc1"})

    def test_unrecognized_field_is_rejected(self):
        with self.assertRaises(ProvenanceLinkTargetError):
            validate_exactly_one_target({"totally_made_up_field": "x"})

    def test_none_values_do_not_count_as_set(self):
        with self.assertRaises(ProvenanceLinkTargetError):
            validate_exactly_one_target({"dataset_id": None, "document_id": None})


class DerivedFactEvidenceTests(unittest.TestCase):
    def test_derived_fact_requires_evidence(self):
        self.assertTrue(requires_evidence("derived_fact"))

    def test_project_note_does_not_require_evidence(self):
        self.assertFalse(requires_evidence("project_note"))

    def test_human_decision_does_not_require_evidence(self):
        self.assertFalse(requires_evidence("human_decision"))


if __name__ == "__main__":
    unittest.main()
