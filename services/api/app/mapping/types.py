"""Shared types for the schema mapping engine (Sprint 2 Part 3)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class MappingSuggestion:
    """One schema_mapping_results row. Always a SUGGESTION -- `status`
    starts at 'suggested' and only a human (via the confirm/reject/
    needs_review API) moves it to 'confirmed'/'rejected'/'needs_review'.
    This dataclass itself never sets status to 'confirmed'."""
    source_field: str
    canonical_field: str | None
    semantic_category: str | None
    source_type: str | None
    canonical_type: str | None
    source_unit: str | None
    canonical_unit: str | None
    mapping_method: str  # 'exact_normalized_alias' | 'context_inferred' | 'unresolved'
    confidence: str  # 'high' | 'medium' | 'low'
    reason: str
    status: str = "suggested"
    metadata: dict = field(default_factory=dict)
