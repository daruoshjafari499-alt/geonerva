"""Types for Sprint 3 Part 2 -- Project Memory & Provenance Graph."""
from __future__ import annotations

from dataclasses import dataclass

ENTRY_TYPES = {"project_note", "observation", "human_decision", "derived_fact"}

# The provenance target kinds a memory_provenance_links row can point at --
# mirrors the nullable FK columns in 0010_project_memory_and_provenance.sql
# exactly, PLUS evidence_id added by 0011_evidence_uncertainty.sql (a memory
# entry, typically a derived_fact, can point at a piece of Evidence instead
# of only a raw pipeline record). Kept as an explicit tuple (not derived by
# reflection) so adding a new reference type is a deliberate, visible change
# here and in the migration together.
PROVENANCE_TARGET_FIELDS = (
    "ingestion_event_id", "document_id", "dataset_id", "validation_run_id",
    "validation_result_id", "schema_mapping_run_id", "schema_mapping_result_id",
    "mapping_review_id", "canonical_materialization_run_id", "canonical_sample_id",
    "canonical_drillhole_id", "canonical_drillhole_interval_id",
    "canonical_coordinate_id", "canonical_assay_result_id", "evidence_id",
)


@dataclass(frozen=True)
class MemoryEntryRecord:
    """One project_memory_entries row, as read from the DB (or constructed
    in a test) -- not a row about to be inserted."""
    id: str
    project_id: str
    entry_type: str
    version: int
    status: str  # 'active' | 'retracted'
    supersedes_entry_id: str | None = None
