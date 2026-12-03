"""
Generic "exactly one of these fields is set" validator (Sprint 3 Part 3
directive: reuse, don't duplicate). Mirrors a DB CHECK(num_nonnulls(...) = 1)
constraint. Used by both the 14-target provenance-link pattern
(memory_provenance_links / evidence_provenance_links) and the 2-target
uncertainty-subject pattern (evidence_id / project_memory_entry_id) -- same
validation shape, different field sets, so the logic lives here once.
"""
from __future__ import annotations


class ExactlyOneFieldError(ValueError):
    pass


def validate_exactly_one(values: dict[str, object | None], allowed_fields: tuple[str, ...]) -> str:
    """`values` maps field name -> value or None. Returns the single
    non-null field's name on success. Raises ExactlyOneFieldError if zero
    or more than one is set, or if an unrecognized key is passed (a typo'd
    field name fails loudly rather than being silently ignored)."""
    unknown = set(values) - set(allowed_fields)
    if unknown:
        raise ExactlyOneFieldError(f"Unrecognized field(s): {sorted(unknown)}")

    set_fields = [name for name in allowed_fields if values.get(name) is not None]

    if len(set_fields) == 0:
        raise ExactlyOneFieldError("Exactly one field must be set; none were provided.")
    if len(set_fields) > 1:
        raise ExactlyOneFieldError(f"Exactly one field must be set; got {len(set_fields)}: {set_fields}")

    return set_fields[0]
