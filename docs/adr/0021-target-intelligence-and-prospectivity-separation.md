# ADR-0021: Target Intelligence and Geological Prospectivity — separation of responsibilities

**Status: PROPOSED — not approved, nothing implemented.** Recorded from the Sprint 4 Part 2 architecture review so the decisions are not lost. Items marked *Open* need explicit human approval.

## Context
Nothing in the repository models a target: only the taxonomy value `target_area` (`0012`) and the project stage `exploration_target` (`0001`) exist. A future Geological Prospectivity Engine (Mode A: user data; Mode B: boundary only) must feed Target Intelligence without duplicated records, circular dependencies or invented scientific conclusions.

## Proposed decisions
1. **Two layers, one-way dependency.** The Prospectivity Engine reads canonical/evidence/GIS data and writes immutable `analysis run` records. Target Intelligence may reference run outputs; run tables never reference target tables. Retrieved data (Mode B) enters the *existing* ingestion → validation → mapping → review → canonical pipeline; "user-provided" vs "retrieved" is a provenance attribute.
2. **Part 2 core objects** (additive migration, not yet written): `exploration_targets` (immutable identity; `target_level` zone|target; `origin_type`), `exploration_target_versions` (linear lineage, `CHECK (supersedes IS NOT NULL OR version = 1)` from day one, optional `spatial_object_id` reusing `canonical_spatial_objects`), `target_lifecycle_events` (append-only event log), `target_evidence_links` (stance supports|contradicts|neutral on the *association*, mandatory reason, supersede chain). Lifecycle (a human process decision) and assessment (evidence-derived) are separate axes; no state means "confirmed deposit".
3. **Fusion and maturity are deterministic on-demand projections** (no stored score, no snapshots in Part 2, `as_of` supported). Maturity is a multidimensional explainable profile — data completeness, source quality/validation, geological support, mineralization evidence, unresolved uncertainty, contradictory evidence — never a single number. Sufficiency judgements stay `not_assessed` until expert-approved, deposit-model-specific rules exist.
4. **Absence is not evidence.** No link = *unassessed*; "insufficient" is a per-domain outcome; missing data is never negative evidence (UNKNOWN ≠ FALSE ≠ ZERO ≠ NOT PRESENT; NOT ASSESSED ≠ KNOWN).
5. **Four distinct clocks:** record creation (`created_at`), observation/sampling time, satellite acquisition time, processing execution time. `created_at` must never stand in for observation time. Structured temporal metadata is deferred to an optional, versioned `evidence_context` (all columns nullable; NULL = "not recorded").
6. **Prospectivity outputs** are `candidate_zone` (area needing prospecting) or `candidate_target` (specific location); a zone need not yield a target. Both retain geometry + SRID, spatial uncertainty (default `not_established`), per-criterion evidence, provenance and run reference, and human-validation status (default `not_reviewed`). Result classes that could imply resource/reserve/deposit are rejected by CHECK.
7. **Promotion is idempotent and human-approved:** one decision record per run output; duplicate candidates are *suggested* from spatial overlap/uncertainty-aware distance plus model/commodity agreement, never auto-merged; scientifically distinct targets stay distinct unless a human links them with a reason.
8. **No universal weights.** Any future ranking is deposit-model-specific, versioned, cited and data-quality-dependent.

## Open decisions (require explicit approval)
- *D1* Where `0013` is validated first (local Supabase stack vs temporary hosted project).
- *D2* Whether Part 2 includes a minimal JSON-geometry endpoint to create spatial objects (none exists today).
- *D3* Taxonomies: `evidence_domain`, lifecycle states, maturity-dimension vocabularies.
- *D4* Where spatial uncertainty lives in Part 2 (on the target version vs an ALTER of live `canonical_spatial_objects`).
- *D5* Definition of "independent" evidence and sufficiency thresholds (needs a geologist).
- *D6* Similarity/overlap thresholds for duplicate detection (scientific policy).
- *D7* Identity of a future worker (delegated user token vs tightly scoped service role).
- *D8* Permitted data sources and licensing for Mode B retrieval.
- *D9* When to harden the live `0010`/`0011` triggers (root version ≠ 1 is currently accepted) via a new migration.

## Out of scope
Resource/reserve estimation, economic or cost modelling, automated drilling decisions, native remote-sensing/raster processing, KMZ/KML ingestion, georeferencing of map sheets, worker infrastructure.

## Draft implementation notes (added with the first code draft; still NOT approved)
Deviations from the proposal above, made to keep the first draft minimal and safe:
- `origin_type` allows only `human_defined` and `imported`; `prospectivity_run` is added by a later forward ALTER once the run table exists.
- No `assessed_by_kind` column on links (only humans assess today); it can be added later with a default.
- Positional uncertainty (D4) is stored on the target *version* (`positional_uncertainty_m > 0` plus a mandatory basis); NULL means "not established".
- A target's geometry must be a `canonical_spatial_objects` row of type `target_area` in the same project (D2: no endpoint to create such objects exists yet).
- Atomic creation uses an RPC (`create_exploration_target`) because PostgREST runs each request in its own transaction. This also avoids the deferred-constraint pattern used in `0010`, which is suspected to conflict with multi-request creation (see the Part 2 report).
- Fusion/maturity vocabularies and domain groupings are marked **provisional** in code (`0.1-draft`) pending expert review (D3/D5).
