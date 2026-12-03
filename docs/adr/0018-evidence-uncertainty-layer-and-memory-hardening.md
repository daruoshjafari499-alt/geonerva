# ADR-0018: Evidence & Uncertainty Layer, and Sprint 3 Part 2 linear-lineage hardening

## Part 2 Hardening (Phase A)

**Decision**: `project_memory_entries` gained two constraints, folded directly into the still-unapplied `0010_project_memory_and_provenance.sql` rather than a separate patch migration: `UNIQUE(supersedes_entry_id)` (at most one direct successor per entry) and `CHECK(supersedes_entry_id IS NULL OR supersedes_entry_id <> id)` (no self-supersession). `app/memory/versioning.py::compute_current_entry` no longer picks a "current" entry via `MAX(version)` among possible siblings — with branching now structurally impossible, there is at most one lineage head, and finding more than one raises `MultipleHeadsError` (a data-integrity signal, not a normal code path) instead of silently guessing.

**Why**: a memory fact's history should read as one sequential story (`V1 → V2 → V3`), not a tree. `MAX(version)`-based "current" selection silently tolerates a data-modeling mistake (two conflicting corrections both claiming to supersede the same fact) by picking one arbitrarily — exactly the kind of silent, unexplainable behavior GeoNerva's provenance principles exist to prevent.

**Why edited in place rather than a new migration**: `0010` had never been applied to any real environment (confirmed in the prior report: "NOT LIVE-APPLIED"). Editing an unapplied migration is not "rewriting history" — nothing has consumed the old shape yet. A dedicated hardening migration would only have made sense if `0010` were already live.

## Evidence & Uncertainty Layer (Part 3)

**1. What Evidence is**: `evidence` (`0011_evidence_uncertainty.sql`) — a typed, strength-rated, sourced claim: `evidence_type` (9-value taxonomy: direct_measurement, laboratory_result, geological_observation, geophysical_observation, remote_sensing_observation, historical_record, human_verified, derived_from_data, external_reference), `statement`, `strength` (`strong`/`moderate`/`weak`/`unknown`) with a **mandatory** `strength_reason` (never a bare label — directive B4), `status` (`active`/`superseded`/`disputed`/`invalidated`).

**2. Evidence vs. Provenance**: Provenance (`memory_provenance_links`, `evidence_provenance_links`) answers *"where did this come from?"* — a mechanical pointer to an exact pipeline record. Evidence answers *"what does this support, and how strongly?"* — a claim with a stated strength and reason. A `canonical_assay_result` is provenance; "this assay result supports a higher-than-background gold grade at S1" is Evidence. Evidence still needs its own provenance (`evidence_provenance_links`) — the claim must trace back to the pipeline record(s) that justify it.

**3. What Uncertainty is**: `uncertainty_assessments` — a separate, append-only record of *how much is or isn't known* about an Evidence row or a Memory Entry, independent of Evidence's own strength rating. Five deterministic states (`known`/`unknown`/`uncertain`/`conflicting`/`not_assessed`), never a probability score. `source` explains *why* a non-`known` state was assigned (7-value taxonomy: insufficient_data, conflicting_data, low_quality_source, unresolved_mapping, unresolved_validation, sparse_sampling, unverified_interpretation), enforced `NOT NULL unless state='known'` by a CHECK constraint.

**4. How Unknown is handled**: `state` is a text enum column, never a boolean or numeric — `unknown` cannot be coerced to `false` or `0` because the column's type doesn't allow it structurally, not just by convention. Nothing in `app/evidence/uncertainty.py` or the migration ever converts a missing measurement into a negative claim.

**5. How conflict is preserved**: `evidence_conflicts` records that two `evidence` rows are known to disagree (`evidence_id_a`, `evidence_id_b`, `note`) — it does not delete, hide, or silently prefer either one. Both evidence rows remain independently queryable (no DELETE policy exists on `evidence` at all), each with its own strength/reason. Deciding which is "correct" is explicitly deferred to a future reasoning layer this Part does not build.

**6. Why no AI reasoning here**: this Part's entire job is to make GeoNerva's existing knowledge *inspectable and honest* — what's known, how strong, how uncertain, what conflicts — not to draw conclusions from it. A future AI layer consumes `evidence`/`uncertainty_assessments` as structured, human-and-machine-readable input; it does not exist yet, and nothing here calls an LLM or scores a probability.

**7. Why GIS/targeting are out of scope**: Evidence and Uncertainty are prerequisites for trustworthy spatial/target reasoning, not the reasoning itself — building spatial targeting on top of an unfinished evidence foundation would mean re-deriving the same "how much do we trust this" logic ad hoc inside the GIS layer instead of once, here.

**8. How this prepares future AI reasoning**: every `evidence` row already carries exactly what a future reasoning engine needs to cite: a typed claim, a strength with a stated reason, full provenance back to source, and (via `uncertainty_assessments`) an explicit statement of what's still unknown or disputed about it. A future AI answer can point at `evidence.id` the same way this Part's own code points at `canonical_assay_result.id` — the citation chain doesn't change shape, it just gets one more consumer.

## Why the provenance-link pattern was reused, not merged into one polymorphic table

**Decision**: `evidence_provenance_links` is a second table, structurally identical to `memory_provenance_links` (same 14 pipeline-stage target columns, same `CHECK(num_nonnulls(...)=1)`), rather than adding an `owner_type`/`owner_id` pair to a single shared link table.

**Alternatives considered**: One `provenance_links` table with `owner_type IN ('memory_entry','evidence')` + `owner_id` — rejected. `owner_id` referencing two different possible tables can't be a real foreign key in Postgres; it would trade 14 real, DB-enforced FK columns for one fake one, reintroducing exactly the "impossible FK / unruly polymorphic relationship" the original Part 2 directive warned against for the *targets*, just moved to the *owner* side instead. Two structurally-identical tables cost a small amount of column duplication in exchange for every relationship — both the owner side and the target side — staying a real, enforced foreign key.

**Consequence**: `memory_provenance_links` did gain one new *target* column (`evidence_id`) in this migration, since a memory entry legitimately can point at a piece of Evidence (not just raw pipeline records) — that is a 15th real FK target on an already-established pattern, not a new polymorphic owner concept.
