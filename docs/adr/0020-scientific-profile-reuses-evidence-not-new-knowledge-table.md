# ADR-0020: Scientific Profile reuses Evidence/Uncertainty as Knowledge; no new storage for Known/Unknown/Uncertain/Conflicting

**Decision**: Sprint 4 Part 1 adds exactly one new table, `project_scientific_profiles` (versioned, human-entered project type/commodity/description -- nothing existing captures this). The "known/unknown/uncertain/conflicting" scientific-context model the directive asks for is NOT a new table: `evidence`, `evidence_conflicts`, and `uncertainty_assessments` (Sprint 3 Part 3) already constitute it. `app/scientific_profile/knowledge.py::classify_knowledge_state` is a deterministic, DB-free function that projects a classification from these existing records at read time.

**Why**: the directive explicitly forbids a "parallel incompatible provenance system." A `knowledge_items` table storing its own copy of what evidence already states would be exactly that -- a second place the same fact could drift out of sync with the first.

**Data inventory is a view, not a table**: `project_data_inventory` (`0013`) follows the same `security_invoker=true` pattern as the Part 4 `gis_*` views -- live counts, never cached, never stale.

**Absence-of-data safety (approved correction)**: `app/scientific_profile/inventory.py::describe_inventory` labels a zero count `no_data_recorded` with an explicit caveat ("this does not establish that no corresponding activity occurred"), never phrased as an activity-absence claim. Covered by a test asserting the exact wrong conclusion (e.g. "no drilling has ever been performed") never appears in the generated text.

**Versioning**: reuses `app/common/versioning.py` via a thin adapter (`app/scientific_profile/versioning.py`), identical pattern to `app/memory/versioning.py` and `app/evidence/versioning.py` -- same linear-lineage guarantees (`UNIQUE(supersedes_profile_id)`, no self-supersede), same deterministic current-version computation.

**Consequences**: `GET /knowledge` walks evidence lineages in the API layer (not a stored join), reusing `app.evidence.versioning.compute_current_evidence` per lineage. This is a repeated computation rather than a cached one -- deliberate, consistent with "determinism" being the Part's own requirement: recomputing from source is what guarantees the same state always produces the same output, with no cache invalidation bug possible.
