"""
Real, runnable tests for Sprint 4 / Part 1 (Project Scientific Profile &
Scientific Context Foundation). Same stdlib `unittest` approach as every
prior part.

Run with: PYTHONPATH=services/api python3 -m unittest discover -s services/api/tests -v
"""
import unittest

from app.common.versioning import CrossProjectSupersessionError, SelfSupersessionError, VersionMismatchError
from app.evidence.types import EvidenceRecord
from app.scientific_profile.inventory import describe_inventory
from app.scientific_profile.knowledge import build_knowledge_item, classify_knowledge_state, find_lineage_root
from app.scientific_profile.types import INVENTORY_CATEGORIES, ProfileRecord
from app.scientific_profile.versioning import compute_current_profile, validate_new_version


def profile(id_, project="p1", version=1, status="active", supersedes=None):
    return ProfileRecord(id=id_, project_id=project, version=version, status=status, supersedes_profile_id=supersedes)


def ev(id_, status="active"):
    return EvidenceRecord(id=id_, project_id="p1", evidence_type="laboratory_result", strength="moderate", status=status, version=1)


def full_counts(**overrides) -> dict:
    counts = {c: 0 for c in INVENTORY_CATEGORIES}
    counts.update(overrides)
    return counts


class ProfileVersioningReuseTests(unittest.TestCase):
    """Confirms scientific-profile versioning genuinely reuses the shared
    app/common/versioning.py logic (approved decision #7), same as Parts 2/3."""

    def test_correct_next_version_accepted(self):
        prev = profile("v1", version=1)
        validate_new_version(previous=prev, new_id="v2", new_project_id="p1", new_version=2)  # no raise

    def test_version_mismatch_rejected(self):
        prev = profile("v1", version=1)
        with self.assertRaises(VersionMismatchError):
            validate_new_version(previous=prev, new_id="v2", new_project_id="p1", new_version=5)

    def test_self_supersession_rejected(self):
        prev = profile("v1", version=1)
        with self.assertRaises(SelfSupersessionError):
            validate_new_version(previous=prev, new_id="v1", new_project_id="p1", new_version=2)

    def test_cross_project_supersession_rejected(self):
        prev = profile("v1", project="p1", version=1)
        with self.assertRaises(CrossProjectSupersessionError):
            validate_new_version(previous=prev, new_id="v2", new_project_id="p2", new_version=2)


class CurrentProfileComputationTests(unittest.TestCase):
    def test_single_profile_is_current(self):
        current = compute_current_profile([profile("v1", version=1)])
        self.assertEqual(current.id, "v1")

    def test_superseded_profile_not_current(self):
        profiles = [profile("v1", version=1, status="superseded"), profile("v2", version=2, status="active", supersedes="v1")]
        current = compute_current_profile(profiles)
        self.assertEqual(current.id, "v2")

    def test_all_versions_remain_in_lineage(self):
        # Directive SS9: "Previous versions remain traceable" -- this test
        # documents that the input list (which the caller fetched from the
        # DB) is never filtered down by this function; only which one is
        # "current" is computed.
        profiles = [profile("v1", version=1, status="superseded"), profile("v2", version=2, status="active", supersedes="v1")]
        compute_current_profile(profiles)
        self.assertEqual(len(profiles), 2)


class DataInventoryNeverBecomesAConclusionTests(unittest.TestCase):
    """Directive SS5/SS7, sharpened by the user's explicit correction:
    zero count -> 'no data currently available', never an activity-absence
    claim like 'no drilling has ever been performed'."""

    def test_zero_drillhole_count_does_not_claim_no_drilling(self):
        counts = full_counts(drillhole_count=0)
        result = describe_inventory(counts)
        self.assertEqual(result["drillhole_count"].availability, "no_data_recorded")
        self.assertIn("currently available", result["drillhole_count"].note)
        self.assertNotIn("never", result["drillhole_count"].note.lower())
        self.assertNotIn("no drilling has", result["drillhole_count"].note.lower())

    def test_zero_sample_count_does_not_claim_no_mineralization(self):
        counts = full_counts(sample_count=0)
        result = describe_inventory(counts)
        note = result["sample_count"].note.lower()
        self.assertNotIn("mineraliz", note)  # the exact wrong conclusion the directive names must never appear

    def test_nonzero_count_is_labeled_data_recorded_with_no_note(self):
        counts = full_counts(sample_count=42)
        result = describe_inventory(counts)
        self.assertEqual(result["sample_count"].count, 42)
        self.assertEqual(result["sample_count"].availability, "data_recorded")
        self.assertIsNone(result["sample_count"].note)

    def test_missing_category_raises_rather_than_silently_omitting(self):
        counts = full_counts()
        del counts["drillhole_count"]
        with self.assertRaises(KeyError):
            describe_inventory(counts)

    def test_unrecognized_category_raises(self):
        counts = full_counts()
        counts["made_up_count"] = 5
        with self.assertRaises(KeyError):
            describe_inventory(counts)

    def test_every_category_covered(self):
        counts = full_counts(document_count=3, dataset_count=1)
        result = describe_inventory(counts)
        self.assertEqual(set(result.keys()), set(INVENTORY_CATEGORIES))


class KnowledgeClassificationTests(unittest.TestCase):
    # Case 1: no uncertainty_assessments row at all -> 'not_assessed', NEVER
    # 'known'. This is the semantic bug fixed in Sprint 4 Part 1 Task 2:
    # absence of an assessment is not the same fact as an explicit
    # confirmation of certainty (NOT_ASSESSED != KNOWN).
    def test_case1_no_assessment_at_all_is_not_assessed_not_known(self):
        state = classify_knowledge_state(head=ev("e1", status="active"), has_conflict=False, latest_uncertainty_state=None)
        self.assertEqual(state, "not_assessed")
        self.assertNotEqual(state, "known")

    # Case 2: an explicit assessment exists with state='known' -> 'known'.
    def test_case2_explicit_known_assessment_is_known(self):
        state = classify_knowledge_state(head=ev("e1", status="active"), has_conflict=False, latest_uncertainty_state="known")
        self.assertEqual(state, "known")

    # Case 3
    def test_case3_unknown_assessment_is_unknown(self):
        state = classify_knowledge_state(head=ev("e1", status="active"), has_conflict=False, latest_uncertainty_state="unknown")
        self.assertEqual(state, "unknown")

    # Case 4
    def test_case4_uncertain_assessment_is_uncertain(self):
        state = classify_knowledge_state(head=ev("e1", status="active"), has_conflict=False, latest_uncertainty_state="uncertain")
        self.assertEqual(state, "uncertain")

    # Case 5
    def test_case5_conflicting_assessment_is_conflicting(self):
        state = classify_knowledge_state(head=ev("e1", status="active"), has_conflict=False, latest_uncertainty_state="conflicting")
        self.assertEqual(state, "conflicting")

    # Case 6: an explicit assessment exists with state='not_assessed' ->
    # 'not_assessed' -- same outcome as Case 1, but via a different path
    # (explicit record vs. no record at all).
    def test_case6_explicit_not_assessed_assessment_is_not_assessed(self):
        state = classify_knowledge_state(head=ev("e1", status="active"), has_conflict=False, latest_uncertainty_state="not_assessed")
        self.assertEqual(state, "not_assessed")

    def test_disputed_evidence_is_conflicting(self):
        state = classify_knowledge_state(head=ev("e1", status="disputed"), has_conflict=False, latest_uncertainty_state=None)
        self.assertEqual(state, "conflicting")

    def test_active_evidence_with_recorded_conflict_is_conflicting(self):
        state = classify_knowledge_state(head=ev("e1", status="active"), has_conflict=True, latest_uncertainty_state=None)
        self.assertEqual(state, "conflicting")

    def test_uncertainty_assessment_overrides_to_unknown(self):
        state = classify_knowledge_state(head=ev("e1", status="active"), has_conflict=False, latest_uncertainty_state="unknown")
        self.assertEqual(state, "unknown")

    def test_uncertainty_assessment_overrides_to_uncertain(self):
        state = classify_knowledge_state(head=ev("e1", status="active"), has_conflict=False, latest_uncertainty_state="uncertain")
        self.assertEqual(state, "uncertain")

    def test_not_assessed_is_not_silently_known(self):
        # Directive SS7: NOT ASSESSED != ABSENT, and must not collapse to 'known'.
        state = classify_knowledge_state(head=ev("e1", status="active"), has_conflict=False, latest_uncertainty_state="not_assessed")
        self.assertEqual(state, "not_assessed")
        self.assertNotEqual(state, "known")

    def test_invalidated_evidence_is_not_a_current_knowledge_item(self):
        state = classify_knowledge_state(head=ev("e1", status="invalidated"), has_conflict=False, latest_uncertainty_state=None)
        self.assertIsNone(state)

    def test_build_knowledge_item_returns_none_for_invalidated(self):
        item = build_knowledge_item(head=ev("e1", status="invalidated"), has_conflict=False, latest_uncertainty_state=None)
        self.assertIsNone(item)

    def test_build_knowledge_item_always_traceable_to_evidence(self):
        item = build_knowledge_item(head=ev("e1", status="active"), has_conflict=False, latest_uncertainty_state=None)
        self.assertEqual(item.evidence_id, "e1")
        self.assertTrue(item.reason)  # never a bare state with no explanation

    def test_classification_is_deterministic(self):
        # Same input, same output, every time -- no randomness, no external call.
        args = dict(head=ev("e1", status="active"), has_conflict=False, latest_uncertainty_state="uncertain")
        results = {classify_knowledge_state(**args) for _ in range(50)}
        self.assertEqual(len(results), 1)


class FindLineageRootTests(unittest.TestCase):
    """Regression coverage for the infinite-loop defect found in the
    original inline lineage-walking loop in get_knowledge (Final Repair
    review) -- every one of these must terminate, never hang."""

    def _ev(self, id_, supersedes=None):
        return EvidenceRecord(
            id=id_, project_id="p1", evidence_type="laboratory_result", strength="moderate",
            status="active", version=1, supersedes_evidence_id=supersedes,
        )

    def test_root_record_returns_itself(self):
        records = {"e1": self._ev("e1")}
        self.assertEqual(find_lineage_root(records, records["e1"]), "e1")

    def test_single_hop_finds_root(self):
        records = {"e1": self._ev("e1"), "e2": self._ev("e2", supersedes="e1")}
        self.assertEqual(find_lineage_root(records, records["e2"]), "e1")

    def test_multi_hop_finds_root(self):
        records = {
            "e1": self._ev("e1"),
            "e2": self._ev("e2", supersedes="e1"),
            "e3": self._ev("e3", supersedes="e2"),
        }
        self.assertEqual(find_lineage_root(records, records["e3"]), "e1")

    def test_dangling_reference_terminates_instead_of_hanging(self):
        # e2 points at "e_missing", which is not in `records` at all.
        records = {"e2": self._ev("e2", supersedes="e_missing")}
        # Must return (not loop forever) -- root falls back to the last
        # record we could actually resolve, which is e2 itself.
        self.assertEqual(find_lineage_root(records, records["e2"]), "e2")

    def test_cycle_terminates_instead_of_hanging(self):
        # Pathological: e1 supersedes e2 and e2 supersedes e1. Should be
        # impossible given the DB's constraints, but the walker must
        # still terminate if it ever happens.
        records = {"e1": self._ev("e1", supersedes="e2"), "e2": self._ev("e2", supersedes="e1")}
        result = find_lineage_root(records, records["e1"])
        self.assertIn(result, {"e1", "e2"})  # any terminating answer; the point is it returned


if __name__ == "__main__":
    unittest.main()
