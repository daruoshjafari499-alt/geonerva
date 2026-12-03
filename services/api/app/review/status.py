"""
Sprint 2 / Part 4 -- Data Preview & Human Review.

Pure, DB-free logic for turning an append-only list of `mapping_reviews`
events into the single "current effective status" a preview UI needs to
show. This is intentionally separate from app/routers/mapping.py so it can
be unit-tested without a database connection (see
services/api/tests/test_human_review.py).

Core rule (directive §6): the LATEST review event by created_at wins for
display purposes, but nothing is ever deleted or overwritten to get there --
`reviews` is expected to be the full, untouched history.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ReviewEvent:
    id: str
    decision: str  # 'approve' | 'reject'
    reviewer_id: str | None
    canonical_field_override: str | None
    reason: str | None
    created_at: str  # ISO8601; string comparison is safe for this format


@dataclass(frozen=True)
class EffectiveReviewState:
    status: str  # 'pending' | 'approved' | 'rejected'
    effective_canonical_field: str | None
    latest_review: ReviewEvent | None
    review_count: int


_DECISION_TO_STATUS = {"approve": "approved", "reject": "rejected"}


def compute_effective_state(
    *, original_canonical_field: str | None, reviews: list[ReviewEvent]
) -> EffectiveReviewState:
    """No reviews yet -> 'pending', original engine suggestion untouched.
    One or more reviews -> the most recent one (by created_at) determines
    status and, if it carries a human override, the effective canonical
    field. Earlier reviews are preserved in `reviews` but do not affect the
    computed state -- exactly the "latest decision wins, history intact"
    rule from directive §6.
    """
    if not reviews:
        return EffectiveReviewState(
            status="pending",
            effective_canonical_field=original_canonical_field,
            latest_review=None,
            review_count=0,
        )

    latest = max(reviews, key=lambda r: r.created_at)
    effective_field = (
        latest.canonical_field_override
        if latest.decision == "approve" and latest.canonical_field_override
        else original_canonical_field
    )
    return EffectiveReviewState(
        status=_DECISION_TO_STATUS[latest.decision],
        effective_canonical_field=effective_field,
        latest_review=latest,
        review_count=len(reviews),
    )
