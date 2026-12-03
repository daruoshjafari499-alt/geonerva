"""Lifecycle rules (Sprint 4 Part 2 draft). A lifecycle state is a human
PROCESS decision, never a scientific finding; no state means "confirmed
deposit". The transition table is mirrored in the migration's trigger
app.validate_target_lifecycle_event; tests compare the two."""
from __future__ import annotations

from datetime import datetime

from app.target_intelligence.types import LIFECYCLE_STATES, LifecycleEvent

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "candidate": frozenset({"under_review", "deferred", "rejected", "withdrawn"}),
    "under_review": frozenset({"prioritized", "deferred", "rejected", "withdrawn"}),
    "prioritized": frozenset({"under_review", "deferred", "rejected", "withdrawn"}),
    "deferred": frozenset({"under_review", "rejected", "withdrawn"}),
    "rejected": frozenset({"under_review"}),
    "withdrawn": frozenset(),
}


class LifecycleError(ValueError):
    pass


def validate_transition(from_state: str | None, to_state: str, reason: str) -> None:
    if to_state not in LIFECYCLE_STATES:
        raise LifecycleError(f"'{to_state}' is not a recognized lifecycle state")
    if not reason or not reason.strip():
        raise LifecycleError("A lifecycle event requires a non-empty reason")
    if from_state is None:
        if to_state != "candidate":
            raise LifecycleError("The first lifecycle event must be 'candidate'")
        return
    if from_state not in LIFECYCLE_STATES:
        raise LifecycleError(f"'{from_state}' is not a recognized lifecycle state")
    if to_state not in ALLOWED_TRANSITIONS[from_state]:
        raise LifecycleError(f"lifecycle transition {from_state} -> {to_state} is not allowed")


def validate_event_chain(events: list[LifecycleEvent]) -> None:
    """seq must run 1..n without gaps, each from_state must equal the
    previous to_state, and every transition must be allowed."""
    ordered = sorted(events, key=lambda e: e.seq)
    previous: LifecycleEvent | None = None
    for expected_seq, ev in enumerate(ordered, start=1):
        if ev.seq != expected_seq:
            raise LifecycleError(f"lifecycle seq must be contiguous from 1 (expected {expected_seq}, got {ev.seq})")
        if previous is None:
            if ev.from_state is not None:
                raise LifecycleError("The first lifecycle event must have from_state NULL")
        elif ev.from_state != previous.to_state:
            raise LifecycleError(f"from_state ({ev.from_state}) does not match the current state ({previous.to_state})")
        validate_transition(ev.from_state, ev.to_state, ev.reason)
        previous = ev


def current_state(events: list[LifecycleEvent], as_of: datetime | None = None) -> str | None:
    """None means NO lifecycle event is recorded (not 'candidate')."""
    visible = [e for e in events if as_of is None or e.created_at <= as_of]
    if not visible:
        return None
    return max(visible, key=lambda e: e.seq).to_state
