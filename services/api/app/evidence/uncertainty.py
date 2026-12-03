"""
Uncertainty model (Sprint 3 Part 3 directives B7-B9). Deliberately simple
and deterministic -- five states, no probability/Bayesian machinery. Reuses
the same exactly-one-subject validation shape as provenance links
(app/common/exactly_one.py) rather than inventing a new pattern.

Core principles (B8, non-negotiable):
- Unknown != Zero.  Unknown != False.  Missing data != negative evidence.
This module never converts an "unknown" state into any of those; it only
validates the shape of an assessment (subject, state/source consistency).
"""
from __future__ import annotations

from app.common.exactly_one import ExactlyOneFieldError, validate_exactly_one
from app.evidence.types import UNCERTAINTY_SOURCES, UNCERTAINTY_STATES

UNCERTAINTY_SUBJECT_FIELDS = ("evidence_id", "project_memory_entry_id")

# Re-exported under a domain-appropriate name.
UncertaintySubjectError = ExactlyOneFieldError


class InvalidUncertaintyStateError(ValueError):
    pass


class MissingUncertaintySourceError(ValueError):
    pass


def validate_uncertainty_subject(evidence_id: str | None, project_memory_entry_id: str | None) -> str:
    """Returns 'evidence_id' or 'project_memory_entry_id' -- whichever is
    set. Raises if zero or both are set (mirrors the DB's
    uncertainty_exactly_one_subject CHECK)."""
    return validate_exactly_one(
        {"evidence_id": evidence_id, "project_memory_entry_id": project_memory_entry_id},
        UNCERTAINTY_SUBJECT_FIELDS,
    )


def validate_state_and_source(state: str, source: str | None) -> None:
    """Mirrors the DB's uncertainty_source_required_unless_known CHECK:
    every state other than 'known' must carry a source explaining WHY
    (directive B9) -- an uncertainty assessment is never just a bare label."""
    if state not in UNCERTAINTY_STATES:
        raise InvalidUncertaintyStateError(f"'{state}' is not a recognized uncertainty state: {sorted(UNCERTAINTY_STATES)}")
    if source is not None and source not in UNCERTAINTY_SOURCES:
        raise InvalidUncertaintyStateError(f"'{source}' is not a recognized uncertainty source: {sorted(UNCERTAINTY_SOURCES)}")
    if state != "known" and source is None:
        raise MissingUncertaintySourceError(f"An uncertainty assessment with state='{state}' requires a source")
