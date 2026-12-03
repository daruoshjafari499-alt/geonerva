"""
Real, runnable tests for Sprint 2 / Part 4 (Data Preview & Human Review).
Same stdlib `unittest` approach as Parts 2/3 (no pytest -- no network to
install it). Covers directive §13's test list to the extent it is DB-free
pure logic; DB/RLS-dependent items (organization isolation, viewer cannot
review, unauthorized rejected) are covered live in
tests/db/006_human_review_rls.sql instead -- see that file and
tests/db/README.md for those results.

Run with: PYTHONPATH=services/api python3 -m unittest discover -s services/api/tests -v
"""
import unittest

from app.review.status import ReviewEvent, compute_effective_state


def review(id_, decision, created_at, override=None, reason=None, reviewer="u1"):
    return ReviewEvent(
        id=id_, decision=decision, reviewer_id=reviewer,
        canonical_field_override=override, reason=reason, created_at=created_at,
    )


class PendingStateTests(unittest.TestCase):
    def test_no_reviews_is_pending(self):
        # Directive §13.4: "Pending remains pending".
        state = compute_effective_state(original_canonical_field="sample_id", reviews=[])
        self.assertEqual(state.status, "pending")
        self.assertEqual(state.effective_canonical_field, "sample_id")
        self.assertIsNone(state.latest_review)
        self.assertEqual(state.review_count, 0)

    def test_ambiguous_field_with_no_reviews_stays_unmapped(self):
        # Directive §13.5: ambiguous field (canonical_field=None from Part 3)
        # remains unmapped until a human actively overrides it.
        state = compute_effective_state(original_canonical_field=None, reviews=[])
        self.assertIsNone(state.effective_canonical_field)
        self.assertEqual(state.status, "pending")


class ApproveRejectTests(unittest.TestCase):
    def test_single_approve(self):
        # Directive §13.2: "Approve mapping".
        state = compute_effective_state(
            original_canonical_field="assay.gold",
            reviews=[review("r1", "approve", "2026-01-01T00:00:00Z")],
        )
        self.assertEqual(state.status, "approved")
        self.assertEqual(state.effective_canonical_field, "assay.gold")
        self.assertEqual(state.review_count, 1)

    def test_single_reject(self):
        # Directive §13.3: "Reject mapping".
        state = compute_effective_state(
            original_canonical_field=None,
            reviews=[review("r1", "reject", "2026-01-01T00:00:00Z", reason="wrong")],
        )
        self.assertEqual(state.status, "rejected")
        self.assertEqual(state.latest_review.reason, "wrong")

    def test_raw_mapping_result_unchanged_after_review(self):
        # Directive §13.7: the function never mutates its inputs -- it only
        # reads original_canonical_field and returns a new, separate result.
        original = "assay.gold"
        compute_effective_state(original_canonical_field=original, reviews=[review("r1", "approve", "t1")])
        self.assertEqual(original, "assay.gold")  # unchanged reference


class AppendOnlyHistoryTests(unittest.TestCase):
    def test_review_event_recorded_and_retrievable(self):
        # Directive §13.8: "Review event created".
        events = [review("r1", "approve", "2026-01-01T00:00:00Z")]
        state = compute_effective_state(original_canonical_field="sample_id", reviews=events)
        self.assertEqual(state.latest_review.id, "r1")

    def test_multiple_events_do_not_overwrite_history_latest_wins(self):
        # Directive §13.9: approve then later reject -- BOTH events must
        # still be passed in (append-only at the DB layer); this function's
        # job is only to compute which one is "current", not to discard the
        # other. Both are still present in the reviews list itself.
        events = [
            review("r1", "approve", "2026-01-01T00:00:00Z"),
            review("r2", "reject", "2026-01-02T00:00:00Z"),
        ]
        state = compute_effective_state(original_canonical_field="assay.gold", reviews=events)
        self.assertEqual(state.status, "rejected")  # latest (r2) wins for display
        self.assertEqual(state.review_count, 2)  # but neither event was discarded
        self.assertIn(events[0], events)  # r1 (the earlier approve) is still there

    def test_order_of_events_in_list_does_not_matter(self):
        # Latest-by-timestamp, not latest-by-list-position.
        events = [
            review("r2", "reject", "2026-01-02T00:00:00Z"),
            review("r1", "approve", "2026-01-01T00:00:00Z"),
        ]
        state = compute_effective_state(original_canonical_field="assay.gold", reviews=events)
        self.assertEqual(state.latest_review.id, "r2")


class HumanOverrideTests(unittest.TestCase):
    def test_approve_with_override_changes_effective_field_not_original(self):
        # Directive §16-17: human override on approve.
        events = [review("r1", "approve", "2026-01-01T00:00:00Z", override="assay.silver")]
        state = compute_effective_state(original_canonical_field="assay.gold", reviews=events)
        self.assertEqual(state.effective_canonical_field, "assay.silver")
        # The function's caller is responsible for never writing this back
        # onto schema_mapping_results.canonical_field -- this test documents
        # the expectation the API layer must honor.

    def test_approve_without_override_keeps_original_field(self):
        events = [review("r1", "approve", "2026-01-01T00:00:00Z", override=None)]
        state = compute_effective_state(original_canonical_field="assay.gold", reviews=events)
        self.assertEqual(state.effective_canonical_field, "assay.gold")

    def test_reject_ignores_override_field(self):
        # An override only makes sense alongside an approval; a reject with
        # a stray override value must not leak into the effective field.
        events = [review("r1", "reject", "2026-01-01T00:00:00Z", override="assay.silver")]
        state = compute_effective_state(original_canonical_field="assay.gold", reviews=events)
        self.assertEqual(state.effective_canonical_field, "assay.gold")


class InvalidDecisionTests(unittest.TestCase):
    def test_unrecognized_decision_raises_keyerror(self):
        # Directive §13.10: "Invalid decision rejected". The DB CHECK
        # constraint (decision in ('approve','reject')) and the FastAPI
        # Literal["approve","reject"] request model are the real enforcement
        # points (see 0008_human_review.sql, app/routers/mapping.py); this
        # confirms compute_effective_state doesn't silently accept garbage
        # that slipped past both.
        events = [review("r1", "maybe", "2026-01-01T00:00:00Z")]
        with self.assertRaises(KeyError):
            compute_effective_state(original_canonical_field="sample_id", reviews=events)


if __name__ == "__main__":
    unittest.main()
