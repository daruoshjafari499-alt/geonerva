"""
Schema Mapping Engine (Sprint 2 Part 3). Deterministic, rule-based,
explainable -- no LLM, no opaque ML classifier (directive §12). Reuses Part
2's dataset-type detection for context (directive says don't build a second
system) rather than re-implementing assay/drillhole detection here.

Confidence levels (directive §5):
- high: exact structural alias (sample_id, hole_id) or a full commodity
  name (Gold, Silver, ...) -- unambiguous on the name alone.
- medium: a bare element symbol (Au, Ag, ...) or a bare interval field
  (From, To) with no reinforcing dataset context yet.
- Confidence is boosted from medium to high when Part 2's dataset-type
  detection independently supports the same interpretation (e.g. "From"/"To"
  in a dataset that also has Hole_ID -- directive §12's own example).
- Ambiguous bare tokens (X, Y, Z, Depth, Value) NEVER get a canonical field
  or a confidence above 'low' -- see alias_registry.AMBIGUOUS_BARE_TOKENS.
- Anything matching nothing gets mapping_method='unresolved', confidence
  'low', status implicitly 'needs_review' once persisted.
"""
from __future__ import annotations

from app.mapping.alias_registry import (
    AMBIGUOUS_BARE_TOKENS,
    COORDINATE_ALIASES,
    ELEMENT_ALIASES,
    FROM_ALIASES,
    HOLE_ID_ALIASES,
    SAMPLE_ID_ALIASES,
    TO_ALIASES,
)
from app.mapping.canonical_schema import canonical_field
from app.mapping.normalize import normalize_column_name
from app.mapping.types import MappingSuggestion
from app.mapping.unit_detection import detect_unit_and_base
from app.validation.domain.detection import detect_possible_type


def _suggest_for_column(column_name: str, possible_type: str | None) -> MappingSuggestion:
    normalized_full = normalize_column_name(column_name)

    # 1. Ambiguous bare tokens -- checked FIRST, before any alias match, so
    # a token that happens to collide with something else never sneaks past
    # the ambiguity guard (directive §11 is non-negotiable).
    if normalized_full in AMBIGUOUS_BARE_TOKENS:
        return MappingSuggestion(
            source_field=column_name, canonical_field=None, semantic_category=None,
            source_type=None, canonical_type=None, source_unit=None, canonical_unit=None,
            mapping_method="unresolved", confidence="low",
            reason=AMBIGUOUS_BARE_TOKENS[normalized_full],
        )

    # 2. Exact structural aliases.
    if normalized_full in SAMPLE_ID_ALIASES:
        return _exact(column_name, "sample_id", "Exact match against the recognized sample identifier alias list.")
    if normalized_full in HOLE_ID_ALIASES:
        return _exact(column_name, "drillhole.hole_id", "Exact match against the recognized drillhole identifier alias list.")
    if normalized_full in COORDINATE_ALIASES:
        target = COORDINATE_ALIASES[normalized_full]
        return _exact(column_name, target, f"Exact match against the recognized coordinate alias list ('{normalized_full}').")

    # 3. From/To -- bare, so medium by default; boosted by drillhole context.
    if normalized_full in FROM_ALIASES or normalized_full in TO_ALIASES:
        target = "drillhole.from" if normalized_full in FROM_ALIASES else "drillhole.to"
        boosted = possible_type == "drillhole"
        confidence = "high" if boosted else "medium"
        reason = "Recognized drillhole interval field name"
        reason += ", reinforced by other drillhole-context columns in this dataset." if boosted else "; confirm this isn't a generic depth column."
        return MappingSuggestion(
            source_field=column_name, canonical_field=target,
            semantic_category=canonical_field(target)["category"], source_type=None,
            canonical_type=canonical_field(target)["canonical_type"], source_unit=None, canonical_unit=None,
            mapping_method="context_inferred" if boosted else "exact_normalized_alias",
            confidence=confidence, reason=reason,
        )

    # 4. Assay elements -- unit-suffix stripped first (e.g. "Au_ppm" -> base
    # "Au", unit "ppm"), then matched against ELEMENT_ALIASES. A full
    # commodity name (Gold, Silver, ...) is unambiguous -> high regardless
    # of context. A bare element symbol (Au, Ag, ...) is medium, boosted to
    # high when assay context (other element/sample_id columns) supports it.
    base_name, detected_unit = detect_unit_and_base(column_name)
    normalized_base = normalize_column_name(base_name)
    if normalized_base in ELEMENT_ALIASES:
        target = ELEMENT_ALIASES[normalized_base]
        is_full_name = len(normalized_base) > 2  # heuristic: symbols are <=2 chars, names are longer
        boosted = possible_type == "assay"
        confidence = "high" if (is_full_name or boosted) else "medium"
        reason_parts = [f"Recognized element/commodity token '{base_name}' for {canonical_field(target)['element_symbol']}"]
        if detected_unit:
            reason_parts[-1] += f" with declared unit '{detected_unit}'"
        elif not is_full_name and not boosted:
            reason_parts[-1] += "; unit not declared in the column name, confirm before assuming ppm/ppb"
        if boosted and not is_full_name:
            reason_parts[-1] += "; reinforced by other assay-context columns in this dataset"
        return MappingSuggestion(
            source_field=column_name, canonical_field=target,
            semantic_category=canonical_field(target)["category"], source_type=None,
            canonical_type=canonical_field(target)["canonical_type"],
            source_unit=detected_unit, canonical_unit="ppm" if detected_unit else None,
            mapping_method="context_inferred" if (boosted and not is_full_name) else "exact_normalized_alias",
            confidence=confidence, reason=" ".join(reason_parts) + ".",
        )

    # 5. Nothing matched -- unresolved, not guessed.
    return MappingSuggestion(
        source_field=column_name, canonical_field=None, semantic_category=None,
        source_type=None, canonical_type=None, source_unit=None, canonical_unit=None,
        mapping_method="unresolved", confidence="low",
        reason="No registered alias or contextual rule matched this field name.",
    )


def _exact(column_name: str, target: str, reason: str) -> MappingSuggestion:
    info = canonical_field(target)
    return MappingSuggestion(
        source_field=column_name, canonical_field=target, semantic_category=info["category"],
        source_type=None, canonical_type=info["canonical_type"], source_unit=None, canonical_unit=None,
        mapping_method="exact_normalized_alias", confidence="high", reason=reason,
    )


def suggest_mappings(columns: list[str]) -> list[MappingSuggestion]:
    """Entry point: given a dataset's column names, return one
    MappingSuggestion per column. `possible_type` reuses Part 2's
    validation-engine detection (app.validation.domain.detection) so
    drillhole/assay context comes from the SAME classification the
    validator already computed -- not a second, possibly-inconsistent
    guess (directive: don't build a second system)."""
    import pandas as pd

    # detect_possible_type expects a DataFrame; an empty one with just the
    # right column names is enough since it only inspects df.columns.
    possible_type, _ = detect_possible_type(pd.DataFrame(columns=columns))
    return [_suggest_for_column(col, possible_type) for col in columns]
