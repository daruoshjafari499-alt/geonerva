# ROADMAP.md

## Sprint 0 — Architecture (complete)
Delivered: this `docs/` set, ADRs, repo scaffold, MVP boundary.

## Sprint 1 — Platform Foundation (schema + RLS applied and DB-tested; web app shell is a placeholder; project API is a stub)
- GitHub repo structure (this scaffold)
- Next.js app shell + design system foundation
- FastAPI service shell + config + health check
- Shared TypeScript types package
- Supabase connection layer (web + api)
- Initial PostgreSQL schema (`0001_init.sql`): organizations, users, projects, project_members, jurisdictions, datasets, documents, audit_logs
- **Foundation hardening (`0002_rls_hardening.sql`)**: complete SELECT/INSERT/UPDATE/DELETE RLS, org (owner/admin/member) + project (owner/editor/viewer) role enforcement at the DB layer, non-recursive `app.*` role-check functions, orphan-owner guards, pgTAP security test suite (`tests/db/`)
- **RLS fix (`0003_rls_fixes.sql`)**: `jurisdictions` table was missing RLS in 0001 — caught by Supabase's security advisor, fixed
- Authentication foundation (Supabase Auth wired, not full UI)
- Basic API: `/health`, `/api/v1/projects`
- Logging, testing foundation, docs
- **Deployed & validated on the real Geonerv Supabase project** (`qpmvesssdatvcjtiigsp`): all 3 migrations applied, security advisor clean except known/accepted PostGIS defaults, pgTAP suite run live — **14/14 passing** (see `tests/db/README.md`)
- Sprint 1 Foundation: **READY** — this is the base Sprint 2 (Data Ingestion & Validation) builds on

## Sprint 2 / Part 1 — Data Ingestion Foundation (complete, validated)
UPLOAD → REGISTER → STORE → BASIC IDENTIFICATION only (no content validation/parsing yet — that's Part 2).
- Extended `documents`/`datasets` (not new tables — see ADR-0009) with file_name, mime_type, file_size, type classification, sha256_hash.
- New `ingestion_events` append-only provenance table.
- New `project-files` Storage bucket, path-scoped RLS reusing existing `app.*` role functions — no second auth system.
- Uploads are immutable: no UPDATE/DELETE policy on storage objects or their metadata rows for end-user sessions.
- FastAPI: real per-request Supabase-JWT passthrough (`app/core/supabase_client.py`) — closes the Sprint 1 "documented but not implemented" auth gap. Endpoints: `GET/POST /api/v1/projects/{id}/documents`, `GET/POST /api/v1/projects/{id}/datasets`.
- Minimal web UI: `/projects/{id}/data` — list + upload, Persian labels for mine-owner mode, generic data model underneath.
- **Validated on the real Geonerva Supabase project**: migration `0004_ingestion_foundation.sql` applied, security advisor clean (no new findings), pgTAP suite `tests/db/002_ingestion_rls.sql` run live — **11/11 passing** (cross-org isolation, viewer read-only, editor upload, cross-project storage isolation).
- **Not yet tested live**: the FastAPI endpoints and Next.js upload flow (no running server/network in the build environment) — code-complete, DB/RLS layer is what's actually proven so far.

## Sprint 2 / Part 2 — Data Validation Engine (complete, validated)
Generic engine + pluggable validators (ADR-0011), never auto-corrects source data (ADR-0012).
- New: `validation_runs`/`validation_results` tables (`0005_validation_foundation.sql`), append-only, RLS mirroring `ingestion_events`.
- Generic validators: file (size/extension/empty-file, async-processing threshold), structural (CSV/XLSX parsing, duplicate columns, empty rows/columns), data quality (nulls, duplicate rows).
- Rule registry (`app/validation/rules.py`): every `rule_code` pre-registered with category/severity/description; unregistered codes fail loudly (`KeyError`), not silently.
- Non-authoritative dataset-type detection (`app/validation/domain/detection.py`): suggests assay or drillhole based on column names, always phrased as a suggestion.
- Domain validators: assay (sample ID, duplicate IDs, non-numeric/qualified values — `<0.01`/`BDL`/`ND` preserved verbatim, never converted), coordinate (lat/lon range checks, missing CRS flagged not guessed), drillhole foundation (Hole ID, From>To, overlapping intervals).
- Dataset profiling (`app/validation/profiling.py`): row/column counts, inferred types, null/unique counts, sample values — derived metadata only, never the dataset itself.
- API: `POST .../datasets/{id}/validate`, `GET .../validation-runs/{id}`, `GET .../validation-runs/{id}/results`, `GET .../datasets/{id}/profile` — same RLS-passthrough client as Part 1, no second auth system.
- Web UI: "بررسی داده" (Validate Dataset) button on the project data page, plain-language status for Mine Owner Mode.
- **Live-tested (real Python execution)**: `services/api/tests/test_validation_engine.py` — **29/29 passing** via `unittest` (pytest unavailable, no network to install it). Caught and fixed two real bugs during development: pandas silently mangles duplicate CSV column names before the validator sees them (fixed by capturing the raw header separately), and a NUL-byte "malformed file" test case wasn't actually rejected by pandas' lenient CSV parser (fixed by adding an explicit NUL-byte check).
- **Live-tested (real Supabase)**: `tests/db/003_validation_rls.sql` — **9/9 passing** against the real Geonerva project (cross-org isolation, viewer read-only, editor can create runs/results). Security advisor: no new findings.
- **Not live-tested**: the FastAPI validation endpoints and the web UI's "Validate Dataset" button end-to-end (no running server in the build environment) — code-complete and unit-tested at the engine level, not exercised through an actual HTTP request/file download from Storage.

## Sprint 2 / Part 3 — Data Normalization & Scientific Schema Mapping (complete, validated)
Answers "what does each field mean in GeoNerva's standard language?" — never changes source data (ADR-0014).
- **Part 2 hardening first** (directive §21, ADR-0013): fixed `validation_runs` identity-field mutability (new trigger) and `ON DELETE CASCADE` erasing validation history on dataset/document deletion (changed to `SET NULL`). Verified live: 4/4 (`tests/db/004_validation_hardening.sql`).
- New: `schema_mapping_runs`/`schema_mapping_results` (`0007_schema_mapping.sql`), append-only, RLS + identity-protection trigger mirroring the hardened `validation_runs` pattern from the start.
- Canonical Schema Registry (`app/mapping/canonical_schema.py`): 17 fields — sample_id, drillhole.hole_id/from/to, 4 coordinate fields, 11 assay elements. Foundation only, not the full Universal Mining Data Model.
- Mapping Rule Registry (`app/mapping/alias_registry.py`): exact normalized-alias lookup for sample/hole/coordinate/element names; ambiguous bare tokens (X, Y, Z, Depth, Value) are hard-excluded — never guessed, always `needs_review` with an explicit reason.
- Unit detection from column NAME only (`app/mapping/unit_detection.py`) — "Au_ppm" identifies unit=ppm; bare "Au" never assumes a unit.
- Context-aware confidence boost (`app/mapping/engine.py`) reuses Part 2's own `detect_possible_type()` — no second detection system — to raise bare element/interval-field confidence from medium to high when dataset context supports it.
- API: `POST .../datasets/{id}/map`, `GET .../schema-mapping-runs/{id}`, `GET .../schema-mapping-runs/{id}/results`, `PATCH .../schema-mapping-results/{id}` (confirm/reject/needs_review) — same RLS-passthrough client, no second auth system.
- Web UI: mapping table on the project data page (source field → GeoNerva meaning → confidence → status), confirm/reject buttons, Mine Owner Mode labels by default with a "جزئیات فنی" (technical details) toggle for Professional Mode.
- **Live-tested (real Python execution)**: `services/api/tests/test_schema_mapping.py` — **17/17 passing** (46/46 combined with Part 2's suite). Caught one incorrect test assumption during development (not a code bug): Part 2's own drillhole detection already treats bare `From`+`To` as sufficient context, confirmed as intended behavior rather than "fixed" (see ADR-0014).
- **Live-tested (real Supabase)**: `tests/db/005_schema_mapping_rls.sql` — **9/9 passing** (cross-org isolation, viewer read-only including the confirm/reject path, editor can create runs/results/confirm, identity-field protection). Security advisor: no new findings.
- **Not live-tested**: the FastAPI mapping endpoints and the web UI's mapping table/confirm-reject buttons end-to-end (no running server in the build environment) — code-complete and unit-tested at the engine level only.

## Sprint 2 / Part 4 — Data Preview & Human Review (complete, validated)
Lets a human see and decide on Part 3's suggestions before anything downstream trusts them (ADR-0015). No auto-approval, ever — not even for exact-alias, high-confidence matches.
- New: `mapping_reviews` (`0008_human_review.sql`) — append-only event log (approve/reject + optional Human Override), no UPDATE/DELETE policy for any role, `reviewer_id default auth.uid()`, a trigger validates the review's `project_id` actually matches its target's project.
- Preview API (`GET .../schema-mapping-runs/{id}/preview`): joins mapping results with sample values from Part 2's existing validation profile (reused, not re-parsed) and the review history, computing current status (pending/approved/rejected) at read time.
- Review API (`POST .../schema-mapping-results/{id}/review`): inserts one event; never mutates the mapping result. The Part 3 `PATCH` endpoint is left in place for compatibility but superseded — the UI uses only the new endpoint.
- Human Override (directive §16-17): UI disables Approve on an ambiguous field (`canonical_field = null`) until the human picks a real canonical field from the registry; that choice is recorded as `canonical_field_override` on the approve event, never written back onto the original suggestion. Validated server-side against the Canonical Schema Registry.
- **Live-tested (real Python execution)**: `services/api/tests/test_human_review.py` — **12/12 passing** (pending/approve/reject, append-only multi-event history, human override, invalid decision). Combined suite: **58/58**.
- **Live-tested (real Supabase)**: `tests/db/006_human_review_rls.sql` — **10/10 passing**: append-only history (2 sequential events both persist), original mapping result untouched after review, cross-project review-target guard, viewer read-only, nobody can update/delete a review event, cross-org isolation. Security advisor: no new findings.
- **Not live-tested**: the FastAPI preview/review endpoints and the web UI's preview table end-to-end (no running server, and FastAPI/httpx aren't installable in this build sandbox — no network egress) — code-complete and logic-tested (`app/review/status.py`) only.

## Sprint 2 / Part 5 (not yet scoped, awaiting direction)

## Sprint 3 / Part 1 — Canonical Data Model & Materialization (complete, validated)
Turns human-APPROVED mappings only into a standard, provenance-linked representation (ADR-0016). No AI, no resource estimation, no geological interpretation — pure structural materialization.
- New: `canonical_materialization_runs`, `canonical_samples`, `canonical_drillholes`, `canonical_drillhole_intervals`, `canonical_coordinates`, `canonical_assay_results`, `canonical_spatial_objects` (reserved for Part 4) — `0009_canonical_data_foundation.sql`.
- Materialization engine (`app/canonical/engine.py`): reads raw rows + a list of already-filtered `ApprovedMapping`s (caller must filter via `app.review.status.compute_effective_state` — a pending/rejected mapping structurally cannot reach this engine), builds sample/drillhole/interval/coordinate/assay entities. Deduplicates drillholes across repeated interval rows; never fabricates a value for an empty cell; assay/coordinate materialization skipped-and-reported (not silently dropped) when a structural prerequisite (e.g. no approved sample_id column) is missing.
- Assay censoring taxonomy (ADR-0016, per explicit user correction): `value_raw`/`value_numeric`/`is_qualified`/`censoring_type` as four separate fields. `<0.01`/`>50` → unambiguous below/above-detection from notation; `BDL` → below-detection (unambiguous abbreviation); `ND`/`-`/`N/A` → `unknown`, never guessed. Enforced by both the Python classifier (`app/canonical/censoring.py`) and a DB CHECK constraint independent of it.
- Coordinates are polymorphic (`owner_type`/`owner_id`) rather than duplicated per entity type; no PostGIS geometry column yet — that's Part 4's job, after a human resolves any `CRS_NOT_DECLARED` finding. `spatial_status` (`complete`/`crs_missing`) is set per coordinate row without ever guessing a CRS.
- Provenance: every canonical row carries `dataset_id` + `schema_mapping_result_id` + `source_row_number` + `canonical_materialization_run_id` — enough to answer "where did this exact value come from?" without a separate provenance table (Part 2 of this Sprint builds the full bidirectional graph on top).
- All canonical tables are append-only (no UPDATE/DELETE policy for any role) with a provenance-consistency trigger blocking cross-project citation, same class of guard as `mapping_reviews` (0008).
- **No new API/UI in this Part** — deliberately out of scope per this Part's own numbered plan (unlike every prior Part). Deferred to a follow-up.
- **Live-tested (real Python execution)**: `services/api/tests/test_canonical_materialization.py` — **20/20 passing** (qualified-value handling, drillhole dedup, non-numeric interval preservation, CRS-missing flagging, coordinate owner inference, provenance/row-number tracking, source-dict non-mutation). **Full regression: 78/78** (58 prior + 20 new) — nothing from Sprint 1/2 broke.
- **Live-tested (real Supabase)**: `tests/db/007_canonical_data_rls.sql` — **12/12 passing**, including the qualified-assay CHECK constraint rejecting a hand-crafted bad row independent of application code, and the cross-project provenance-guard trigger. Security advisor: no new findings.
- **Not live-tested**: no API/UI exists yet for this Part to test end-to-end (see above) — the engine itself is proven at the unit level and the schema is proven live on Supabase; nothing beyond that exists to test yet.

## Sprint 3 / Part 2 — Project Memory & Provenance Graph Foundation (complete, validated — live-applied)
Relational provenance, not a new graph system (ADR-0017). Reuses every existing pipeline table's FK chain instead of duplicating it.
- New (prepared, not yet live): `project_memory_entries` (facts/notes/decisions not already captured elsewhere — `project_note`/`observation`/`human_decision`/`derived_fact`; fully immutable, versioned via `supersedes_entry_id`) and `memory_provenance_links` (15 typed nullable FK columns after Part 3 added `evidence_id`, exactly one non-null per row).
- **Phase A hardening (folded into 0010 since never applied live — ADR-0018)**: `UNIQUE(supersedes_entry_id)` + `CHECK(id <> supersedes_entry_id)` make lineage strictly LINEAR — one successor max, no self-supersede. `compute_current_entry` no longer picks via `MAX(version)`; with branching now impossible, it's deterministic by construction and raises `MultipleHeadsError` if that invariant is ever violated.
- A `derived_fact` entry requires ≥1 provenance link, enforced by a deferred constraint trigger checked at COMMIT.
- Cross-project integrity: two triggers close the citation-forgery gap closed for `mapping_reviews` (0008) and canonical data (0009).
- Minimal API (`app/routers/memory.py`): create entry (+links), list, retrieve, retrieve full lineage.
- **Live-tested (real Python execution)**: `services/api/tests/test_project_memory.py` — **22/22 passing** (was 18, +4 hardening tests: self-supersede, duplicate-successor, deterministic-current). Versioning logic refactored into `app/common/versioning.py`, reused (not duplicated) by Part 3's Evidence layer.
- **LIVE-APPLIED**: migration `0010` was applied to the real Geonerva Supabase project on 2026-09-18. `tests/db/008_project_memory_provenance.sql` (18 cases) run live — **18/18 passing**.

## Sprint 3 / Part 3 — Evidence & Uncertainty Layer (complete, validated — live-applied)
Makes GeoNerva's current knowledge inspectable and honest — what's known, how strong, how uncertain, what conflicts — without drawing conclusions from it (ADR-0018). No AI reasoning, no GIS, no resource estimation.
- New (prepared, not yet live, `0011_evidence_uncertainty.sql`): `evidence` (typed claims, mandatory strength+reason, linear-lineage versioning reused from Part 2 via `app/common/versioning.py`), `evidence_provenance_links` (same 14-target pattern as `memory_provenance_links`, deliberately a separate table rather than a shared polymorphic owner — see ADR-0018), `evidence_conflicts` (disagreeing evidence preserved, never silently dropped), `uncertainty_assessments` (known/unknown/uncertain/conflicting/not_assessed, source required unless known).
- `memory_provenance_links` gained a 15th target column, `evidence_id` — a derived_fact memory entry can now be evidenced by an Evidence row, not only a raw pipeline record.
- Shared logic extracted to avoid duplication (directive B12): `app/common/versioning.py` (linear-lineage rules), `app/common/exactly_one.py` (exactly-one-of-N-fields validation) — both `app/memory/*` and `app/evidence/*` are now thin domain adapters over these.
- **Live-tested (real Python execution)**: `services/api/tests/test_evidence_uncertainty.py` — **25/25 passing** (versioning reuse, current-evidence computation incl. disputed/invalidated handling, conflict pair validation, uncertainty subject/state/source rules, unknown-never-coerced-to-falsy). **Full regression: 125/125** (100 prior + 25 new) — nothing from Sprint 1/2/3-Parts-1-2 broke.
- **LIVE-APPLIED**: migration `0011` was applied to the real Geonerva Supabase project on 2026-09-18. `tests/db/009_evidence_uncertainty_rls.sql` (26 cases — corrected from an initial test-script miscount, see file header) run live — **26/26 passing**. Full regression after both migrations: **125/125 passing**.
- **No API/UI beyond Part 2's minimal router** — no GIS, no reasoning endpoints, no target/resource endpoints.

## Sprint 3 / Part 4 — GIS Project Intelligence Foundation (complete, validated — live-applied)
Never guesses a CRS — the single hardest rule in this Part (ADR-0019). Extends `canonical_spatial_objects` (reserved empty since Part 1) rather than duplicating it; materializes Part 1's raw coordinates into real PostGIS geometry only when the source declared an unambiguous EPSG code.
- New (prepared, not yet live, `0012_gis_project_intelligence_foundation.sql`): `canonical_spatial_objects` extended with `geometry`/`geometry_type`/`srid`/`spatial_status`/`evidence_id`/`memory_entry_id`/`created_by`/`human_reason` + an 18-value extensible taxonomy; new table `canonical_coordinate_geometries` (1:1 with `canonical_coordinates`, append-only); three GeoJSON read views (`gis_sample_points`, `gis_drillhole_collars`, `gis_spatial_objects`) using `security_invoker = true` so RLS applies to the querying user, not the view owner.
- No drillhole trace/LineString table — no Sprint has ever ingested survey/deviation data, so one would sit permanently empty; collar points only, each explicitly marked `trace_status: "collar_only_no_survey_data"`.
- Python engine (`app/gis/{crs.py, spatialize.py, geojson.py}`): `parse_srid()` accepts only strict `EPSG:<n>` patterns (not bare numbers, not recognizable names like "WGS84" without a code); `spatialize_coordinate()` returns `complete`/`crs_missing`/`ambiguous`/`invalid` — geographic and projected coordinate pairs are never combined, and both present at once is `ambiguous`, never resolved by guessing.
- API (`app/routers/gis.py`): `GET .../gis/layers` (per-layer counts, for honest empty states), `GET .../gis/spatial-objects|samples|drillhole-collars` (GeoJSON FeatureCollections, with a Python-side bbox filter — documented as a foundation-level limitation, not a PostGIS `ST_Intersects` query yet), `GET .../gis/spatial-objects/{id}` (feature detail with one-hop provenance), `POST .../gis/coordinates/{id}/spatialize` (runs the engine, never fabricates a result).
- Web UI (`apps/web/app/projects/[id]/map/page.tsx`): MapLibre GL JS (open-source, no vendor key, renders GeoJSON natively — ADR-0019 for why over alternatives) — pan/zoom/fit-to-project, layer toggles with counts, feature click → Owner Mode (plain-language) or Professional Mode (raw provenance JSON) detail panel, explicit empty-state messaging that names CRS as a likely cause when data exists but isn't mapped.
- **Live-tested (real Python execution)**: `services/api/tests/test_gis.py` — **21/21 passing** (CRS parsing incl. rejecting bare numbers and un-coded names, geographic/projected spatialization, ambiguous/invalid/crs_missing paths, GeoJSON conversion, taxonomy). **Full regression: 146/146** (125 prior + 21 new) — nothing from Sprint 1/2/3 Parts 1-3 broke. A Part 2 file (`app/validation/domain/coordinate.py`) was touched only to export two existing range constants for reuse — logic unchanged, confirmed by re-running its own test suite untouched.
- **LIVE-APPLIED**: migration `0012` was applied to the real Geonerva Supabase project on 2026-09-19. `tests/db/010_gis_foundation_rls.sql` (19 cases) run live — **19/19 passing**. Geometry columns, SRID definitions, and `security_invoker=true` on all three views independently verified via direct schema queries. API/UI: **NOT LIVE-TESTED** (no running server/browser environment in the build sandbox).
- **Known limitation, stated plainly**: bbox spatial filtering is a Python post-fetch filter, not a PostGIS `ST_Intersects` RPC — the GiST spatial indexes are in place for that future RPC, but it isn't built in this pass.

## Sprint 4 / Part 1 — Project Scientific Profile & Scientific Context (local code complete; migration 0013 NOT APPLIED; DB test NOT RUN)
- `0013_project_scientific_profile.sql` (prepared, not applied): `project_scientific_profiles` (linear-lineage versions, no UPDATE/DELETE, `CHECK (supersedes_profile_id IS NOT NULL OR version = 1)`) and the `project_data_inventory` view (`security_invoker = true`, raw counts only). ADR-0020.
- Knowledge (known / unknown / uncertain / conflicting / not_assessed) is a deterministic Python projection over existing evidence, uncertainty and conflict rows — no new table. A missing uncertainty assessment yields `not_assessed`, never `known` (fixed after review).
- API (code only, never executed): `GET .../scientific-profile`, `.../data-inventory`, `.../knowledge`, `.../knowledge/{evidence_id}`. No endpoint creates a profile.
- Verified by execution: 33 Python tests. **Not verified:** `tests/db/011_scientific_profile.sql` (37 assertions, never run), the API, and the migration itself.
- Known issue: the same "root version unchecked" gap exists in the live `0010`/`0011` triggers; fixing it needs a separately approved migration.

## Sprint 4 / Part 2 — Target Intelligence (local backend/domain implementation; migrations not applied; runtime validation BLOCKED)
Phase 0 (validate `0013` + test `011` on a non-production database) could not run: no Postgres/Docker/network in the build sandbox, no staging Supabase project, and a temporary hosted project needs the owner's explicit cost agreement (runbook: `docs/runbooks/nonprod-db-validation.md`). Meanwhile the first implementation draft exists as **code only**:
- `infra/supabase/migrations/0014_target_intelligence_foundation.sql` (**DRAFT, not applied; needs `0013` first**): `exploration_targets` (immutable identity), `exploration_target_versions` (linear lineage, root-version CHECK from day one, optional `target_area` geometry reused from `canonical_spatial_objects`, positional uncertainty NULL = not established), `target_lifecycle_events` (human process decisions, trigger-checked transitions), `target_evidence_links` (stance on the association, mandatory reason, one chain per target/evidence pair), two `security_invoker` views, and an atomic `create_exploration_target()` RPC. Insert-only; no score/economic columns.
- `services/api/app/target_intelligence/`: lifecycle rules, versioning/`as_of`, evidence fusion (supports / contradicts / neutral / **unassessed** / per-domain "insufficient" under a provisional rule), and a **seven-dimension maturity profile** (no single score; every dimension carries state, drivers, missing information and a provisional rule id).
- Verified by execution: Target Intelligence domain and Router tests are part of the current **227/227 passing** Python regression. The local Next.js production build also passes. **Not verified:** `tests/db/012_target_intelligence.sql` (64 assertions, written, never run), the migration, and live HTTP/API behavior against Supabase.
- Local UI now supports target creation/listing, target-version creation/history, lifecycle event creation/timeline, evidence-link add/supersede/history, and explainable inspection through real API calls. End-to-end runtime verification remains pending.
- Prepared migration `0015_target_intelligence_concurrency.sql` adds SECURITY INVOKER append RPCs that lock the immutable target identity row before computing and inserting the next version/event/link. It is not applied; true two-session race testing remains pending on a non-production PostgreSQL-compatible environment.
- Decisions D2–D6 of ADR-0021 were resolved with conservative **defaults** (listed at the end of the migration) that still need explicit approval.

## Sprint 4 — Targeting & Next-Best-Action
Target concept, evidence-fusion scaffolding (explainable, not a black-box score), Next-Best-Action recommendations, Project Maturity Dashboard.

## Later (architected for, not built yet)
Advanced 3D modelling, resource estimation, geophysical inversion, mine planning, full mobile field app, drone/LiDAR, billing, advanced regulatory automation, further tool adapters (Leapfrog/Datamine/Micromine/Vulcan/GOCAD).

## Manual/external accounts needed
| When | What | Why |
|---|---|---|
| Sprint 1 | Supabase project | DB, storage, auth |
| Sprint 1 | GitHub repo (push this scaffold) | version control |
| Later | AI provider key (Anthropic/OpenAI etc., if not already available) | orchestrator/embeddings |
| Future mobile sprint | Apple Developer + Google Play accounts | app store distribution |
| Future | Domain + hosting (Vercel/etc. for web, Fly/Render/etc. for API) | production deploy |
