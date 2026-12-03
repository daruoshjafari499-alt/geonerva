# DATA_MODEL.md — Universal Mining Data Model

## Design rules
- Every major entity: `id UUID`, `created_at`, `updated_at`, `created_by`, `project_id` (where applicable), `version`/`status`, provenance fields where relevant.
- Raw data is never overwritten — validated/interpreted data are separate, linked records, not in-place mutations.
- Every AI-derived conclusion links to evidence rows via the Evidence/Lineage tables (see `AI_ARCHITECTURE.md`).

## Core entity groups (Sprint 0 conceptual model)

**Identity & Project**
`organizations, users, organization_members, projects, project_members, roles, jurisdictions, tenements/licenses, audit_logs`

**Ingestion & Documents** (extended in Sprint 2 Part 1 — see ADR-0009)
`documents` — reports, field notes, images, other attachments: `file_name, mime_type, file_size, document_type (report/field_note/image/other), description, sha256_hash, storage_path, ...` (plus the original Sprint 1 fields).
`datasets` — structured/tabular/geospatial files: `file_name, mime_type, file_size, dataset_type (csv/xlsx/xls/geospatial/other), row_count, column_count, sha256_hash, storage_path, ...`.
`ingestion_events` — append-only provenance/audit trail per upload (`event_type`, `status`, `message`, `metadata jsonb`, linked to a `document_id` or `dataset_id`).
`document_extractions` — not yet built (Data Validation phase).
Every dataset/document retains: original file ref in Storage, source, uploader, timestamp, format, CRS (datasets), version, processing_history, sha256 hash. **Uploads are immutable** — no UPDATE/DELETE path exists for the stored file or its row from a normal user session (see `SECURITY.md`); reprocessing creates new derived records, never overwrites the source.

**Geology & GIS**
`geological_units, structures, faults, folds, alteration_zones, mineralization_occurrences`

**Sampling & Assay**
`samples, assays, qaqc_records (standards/blanks/duplicates)`

**Drilling**
`drillholes, collars, surveys, geological_intervals, lithology_intervals, alteration_intervals, mineralization_intervals, assay_intervals, composites`

**Geophysics & Remote Sensing**
`geophysical_surveys, geophysical_grids, remote_sensing_datasets, spectral_indices`

**Interpretation & AI**
`interpretations, geological_models, model_versions, targets, prospects, evidence, evidence_links, decisions, recommendations, confidence_scores, uncertainty_records` — not yet built (post-Sprint-2 stages).

**Validation** (Sprint 2 Part 2 — see ADR-0011, ADR-0012)
`validation_runs` — one row per validation execution, linked to a `document_id` or `dataset_id`, `validation_type`, `status` (pending/running/passed/warning/failed derived from worst finding severity, never invented independently), `summary jsonb` (finding counts + dataset profile when applicable).
`validation_results` — individual findings: `severity` (info/warning/error), `category`, `rule_code` (registered in `services/api/app/validation/rules.py` — never inline-invented), `message`, `field_name`/`row_number`/`value_reference` for traceability back to the exact source cell.
Both tables are **append-only**: re-validating a dataset creates a new `validation_runs` row rather than overwriting the previous one, preserving history for Project Memory. No validator ever writes back to `documents`/`datasets`/Storage — validation is strictly read-only with respect to the source artifact. Identity fields (`project_id`, `dataset_id`/`document_id`, `created_by`, `created_at`) are protected from arbitrary UPDATE by a trigger, and the dataset/document foreign keys use `ON DELETE SET NULL` rather than `CASCADE`, so deleting a dataset never erases its validation history (Sprint 2 Part 3 hardening — ADR-0013).

**Schema Mapping** (Sprint 2 Part 3 — see ADR-0014)
`schema_mapping_runs` — one row per mapping execution, linked to a dataset/document and (when available) the validation run whose profile it read column names from.
`schema_mapping_results` — one row per source column: `source_field` (verbatim, never altered), `canonical_field` (nullable — null means unresolved/ambiguous, never a guess), `semantic_category`, `source_unit`/`canonical_unit`, `mapping_method` (`exact_normalized_alias`/`context_inferred`/`unresolved`), `confidence` (`high`/`medium`/`low`), `status` (`suggested`/`confirmed`/`rejected`/`needs_review` — a Part 3-era field, superseded for display purposes by Part 4's computed status, see below), `reason` (human-readable, always populated). Same append-only + identity-protection-trigger pattern as `validation_runs` (applied here from the start, not as a follow-up fix).

**Human Review** (Sprint 2 Part 4 — see ADR-0015)
`mapping_reviews` — append-only event log, one row per human decision: `schema_mapping_result_id`, `project_id` (validated by trigger to match the result's own project_id), `reviewer_id` (defaults to `auth.uid()`), `decision` (`approve`/`reject`), `canonical_field_override` (nullable — a Human Override per directive §17, only meaningful with `approve`), `reason`, `created_at`. No UPDATE or DELETE policy exists for any role — a correction is a new row, never an edit. "Current status" for a mapping result (pending/approved/rejected) is computed at read time from the latest review event, not stored as a mutable column (`app/review/status.py`).

**Canonical Data** (Sprint 3 Part 1 — see ADR-0016)
Materialized ONLY from mapping results whose effective status is `approved` — a `suggested`/`pending`/`rejected` mapping never reaches these tables. Entities: `canonical_samples`, `canonical_drillholes`, `canonical_drillhole_intervals`, `canonical_coordinates` (polymorphic `owner_type`/`owner_id`, no PostGIS geometry yet — that waits for a declared CRS), `canonical_assay_results`, plus a reserved-but-empty `canonical_spatial_objects` for Sprint 3 Part 4. Every row carries the same provenance quartet: `dataset_id`, `schema_mapping_result_id`, `source_row_number`, `canonical_materialization_run_id`. Assay results split `value_raw` (always populated) from `value_numeric` (populated only for clean, unqualified numbers) via `is_qualified`/`censoring_type` (`below_detection`/`above_detection`/`non_detect`/`unknown`) — a qualified value like `<0.01` never produces a numeric value, enforced by a DB CHECK constraint, not just application code. All canonical tables are append-only (no UPDATE/DELETE policy for any role), same immutability class as `mapping_reviews`.

**Project Memory & Provenance** (Sprint 3 Part 2, hardened Phase A — see ADR-0017, ADR-0018 — ✅ migration `0010` live-applied to Geonerva on 2026-09-18)
`project_memory_entries` — facts/notes/decisions NOT already a first-class row elsewhere in the pipeline: `entry_type` (`project_note`/`observation`/`human_decision`/`derived_fact`), `title`, `content jsonb`, `status` (`active`/`retracted` — deterministic only, Part 3 owns confidence/uncertainty), `supersedes_entry_id` (self-FK for versioning), `version`, `reason`, `created_by` (defaults to `auth.uid()`). Fully immutable — no UPDATE policy at all. A `derived_fact` entry requires at least one provenance link (deferred constraint trigger, checked at commit). **Hardened**: `UNIQUE(supersedes_entry_id)` + `CHECK(supersedes_entry_id <> id)` make lineage strictly linear — one successor per entry, no self-reference — so "current version" is deterministic by construction, never a `MAX(version)` guess among possible siblings.
`memory_provenance_links` — links a memory entry to exactly one existing pipeline record OR a piece of Evidence via 15 typed, individually FK-enforced nullable columns (`ingestion_event_id` through `canonical_assay_result_id`, plus `evidence_id` added by 0011), `CHECK (num_nonnulls(...) = 1)`. `source_row_number`/`source_field_name` are plain columns for the common tabular case. Also append-only.

**Evidence & Uncertainty** (Sprint 3 Part 3 — see ADR-0018 — ✅ migration `0011` live-applied to Geonerva on 2026-09-18)
`evidence` — typed, strength-rated claims: `evidence_type` (9-value taxonomy), `statement`, `strength` (`strong`/`moderate`/`weak`/`unknown`, always paired with a mandatory `strength_reason`), `status` (`active`/`superseded`/`disputed`/`invalidated`). Same linear-lineage versioning as `project_memory_entries`, reused (not reimplemented) via `app/common/versioning.py`.
`evidence_provenance_links` — structurally identical to `memory_provenance_links` (same 14 pipeline-stage targets, same exactly-one CHECK) — a second table rather than a shared polymorphic owner, so both the link's *owner* and its *target* stay real, DB-enforced foreign keys (see ADR-0018 for why a single `owner_type`/`owner_id` table was rejected).
`evidence_conflicts` — records that two `evidence` rows are known to disagree, without deleting or hiding either one (`evidence_id_a <> evidence_id_b` enforced by CHECK).
`uncertainty_assessments` — `known`/`unknown`/`uncertain`/`conflicting`/`not_assessed` about an `evidence` row or a `project_memory_entries` row (exactly one subject, `CHECK(num_nonnulls(evidence_id, project_memory_entry_id)=1)`), with `source` required for every state except `known`. Append-only; "current" uncertainty is simply the most recent assessment by `created_at` — no branching-prevention complexity, since every assessment is a legitimate historical data point, not a correction of a wrong one.

**GIS / Spatial** (Sprint 3 Part 4 — see ADR-0019 — ✅ migration `0012` live-applied to Geonerva on 2026-09-19)
`canonical_spatial_objects` (table shell created empty in Part 1, extended here) — `object_type` (18-value extensible taxonomy: exploration_area, license_boundary, geological_unit, fault, sample_location, drillhole_collar, target_area, ...), `geometry`/`geometry_type`/`srid` (all three required together whenever `spatial_status='complete'`, enforced by CHECK), `evidence_id`/`memory_entry_id` (optional links), `human_reason` (required when an object has no dataset/materialization/evidence/memory provenance at all).
`canonical_coordinate_geometries` — materializes a `canonical_coordinates` row (Part 1) into real PostGIS geometry, one row per coordinate (`UNIQUE(canonical_coordinate_id)`), only when `app/gis/spatialize.py` resolves an unambiguous CRS from `crs_declared` (never guessed — see `app/gis/crs.py`). `srid` is redundantly stored alongside the geometry's own embedded SRID with a CHECK they match. Geographic (lat/lon) and projected (easting/northing) values are never combined into one point.
Three read views (`gis_sample_points`, `gis_drillhole_collars`, `gis_spatial_objects`), each `WITH (security_invoker = true)` so they enforce the underlying tables' RLS as the querying user, not the view owner — necessary because PostgREST can't serialize a `geometry` column to GeoJSON on its own, so each view does that conversion (`ST_AsGeoJSON`) server-side.
No drillhole trace/LineString table exists — no Sprint through Part 3 ingests survey/deviation data, so one would sit permanently empty (ADR-0019).

**Scientific Profile** (Sprint 4 Part 1 — ADR-0020 — ⚠️ migration `0013` prepared, **not applied**)
`project_scientific_profiles` — human-entered `project_type` / `commodity_context` / `description`, versioned by a strictly linear supersession chain (`UNIQUE(supersedes_profile_id)`, no self-supersede, `CHECK (supersedes_profile_id IS NOT NULL OR version = 1)`, trigger-checked `version = previous + 1` within one project); insert-only. `project_data_inventory` is a `security_invoker = true` view of raw per-project counts; a zero count means "no data recorded", never a scientific conclusion. Knowledge states are *not* stored: they are computed in Python from `evidence`, `evidence_conflicts` and `uncertainty_assessments` (no assessment ⇒ `not_assessed`).

**Roadmap & Regulatory**
`project_stages, project_maturity_map (domain → maturity), roadmap_steps, regulatory_requirements, regulatory_submissions`

**Field (future mobile)**
`field_observations, field_media (photo/video/voice), gnss_points, sync_log`

Each table above gets its own migration file under `infra/supabase/migrations/` as it's implemented — `0001_init.sql` ships the identity/project/ingestion/audit foundation for Sprint 1; the rest land incrementally per sprint, each with an ADR if the shape deviates from this doc.

## Versioning strategy
- `geological_models` and `interpretations` are append-only + `model_version` (integer, monotonic per project) rather than mutated in place, so Project Memory can answer "what did we believe before, and why did it change".

## RLS strategy (summary — full detail in `SECURITY.md`)
- Every project-scoped table has `project_id NOT NULL` and full CRUD RLS policies keyed off `project_members` (via `app.*` helper functions, not inline recursive subqueries — ADR-0007).
- Organization-level tables keyed off `organization_members` the same way.
- No table is publicly readable by default; no INSERT/UPDATE/DELETE is possible without a matching role (viewer = read-only, enforced in Postgres, not just the API).
- See `infra/supabase/migrations/0002_rls_hardening.sql` for the actual policies and `tests/db/` for the security test suite.

**Target Intelligence** (Sprint 4 Part 2 — ADR-0021 — ⚠️ migration `0014` is a DRAFT, not applied)
`exploration_targets` (immutable identity: `target_level` zone|target, `origin_type` human_defined|imported), `exploration_target_versions` (linear lineage; optional `target_area` geometry via `canonical_spatial_objects`; `positional_uncertainty_m > 0` with a mandatory basis, NULL = not established), `target_lifecycle_events` (human process decisions candidate → under_review → prioritized/deferred/rejected/withdrawn; no state means "confirmed deposit"), `target_evidence_links` (stance supports|contradicts|neutral on the *association*, mandatory reason; no link = unassessed, never neutral). Views `target_current_state` and `target_evidence_current_links` are `security_invoker`. Fusion and maturity are not stored: they are deterministic projections in `app/target_intelligence/`.
