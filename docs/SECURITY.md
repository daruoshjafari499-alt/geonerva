# SECURITY.md

## Multi-tenancy
`Organization → Project → data`. Every project-scoped table carries `project_id`; every org-scoped table carries `organization_id`. No cross-tenant reads possible at the DB layer.

## Authentication & Authorization
- Supabase Auth for identity (email/password + future OAuth providers).
- Authorization enforced primarily via Postgres **Row Level Security**, not just app-layer checks — full SELECT/INSERT/UPDATE/DELETE policies on every Sprint 1 table (`infra/supabase/migrations/0002_rls_hardening.sql`), not just SELECT.
- Role model: organization roles `owner / admin / member`; project roles `owner / editor / viewer`. Org owner/admin implicitly manage/view all projects in their org. Viewers are read-only at the DB level — an app bug can't turn a viewer into a writer.
- Role checks are centralized in non-recursive `app.*` `SECURITY DEFINER` helper functions (`app.current_org_role`, `app.is_org_member`, `app.current_project_role`, `app.is_project_member`, `app.current_project_org_role`) rather than repeated ad-hoc subqueries — see ADR-0007.
- A guard prevents deleting the last remaining owner of an org or project (orphan prevention).
- FastAPI validates the Supabase JWT on every request; no endpoint trusts client-supplied org/project claims — RLS is the actual enforcement boundary, FastAPI checks are a UX layer on top, not the security boundary itself.
- Security test coverage: `tests/db/001_tenant_isolation_and_roles.sql` (pgTAP) — see that file's README for execution status.

## Secrets
- Supabase service role key, DB password, AI provider keys: server-side only, in environment variables / secret manager — never in frontend code, never committed to GitHub.
- `.env.example` ships with placeholders only; `.env`/`.env.local` are gitignored.

## Storage
- Files in Supabase Storage, bucket `project-files` (private, not public), path convention `organizations/{organization_id}/projects/{project_id}/documents|datasets/{file_name}`.
- `storage.objects` RLS (Sprint 2 Part 1, `0004_ingestion_foundation.sql`) parses the path via `storage.foldername(name)` and reuses the same `app.*` role-check functions as every other table — no separate authorization system for files. SELECT: project member or org owner/admin. INSERT: project owner/editor or org owner/admin — viewers cannot upload. **No UPDATE or DELETE policy exists for end-user sessions**: uploaded source files are immutable artifacts by construction, not just by convention; only the service role (administrative, out-of-band) can remove one.
- API-layer uploads (`services/api/app/routers/ingestion.py`) use a per-request Supabase client scoped to the caller's own JWT (see below) — the API never uploads with the service role key on a user's behalf, so storage RLS applies to API-driven uploads exactly as it does to direct client uploads.

## API authentication (Sprint 2 Part 1)
Sprint 1 left this as a documented gap ("FastAPI validates the Supabase JWT" was aspirational, not implemented). Fixed now with the minimum real integration: `app/core/supabase_client.py` extracts the caller's bearer token and builds a Supabase client authenticated as that user (anon key + user JWT, via `postgrest.auth(token)`), so every query FastAPI makes runs through PostgREST *as that user* — RLS is what actually authorizes it, not FastAPI code. A missing/malformed `Authorization` header is rejected locally with 401 before any query runs; an invalid/expired token is rejected by Supabase itself on the first real query. This is deliberately **not** a second authorization system — FastAPI holds no role/permission logic of its own for project data. The validation API (`app/routers/validation.py`, Sprint 2 Part 2) reuses this exact same client — no new authorization path was added for it.

## Validation data (Sprint 2 Part 2)
`validation_runs`/`validation_results` RLS mirrors `ingestion_events`: any project member (including viewers) can read validation history; only project editor/owner or org owner/admin can trigger a run or write results. Viewers cannot trigger validation, consistent with them being unable to upload in the first place. Both tables are append-only for end-user sessions — no DELETE policy, and the only UPDATE policy is narrowly for the validation engine to move a run through pending → running → passed/warning/failed, gated by the same editor/owner check as insert.

## Validation hardening (Sprint 2 Part 3, ADR-0013)
Two gaps found by inspecting Part 2's own migration before building Part 3 on it: (1) the `validation_runs` UPDATE policy gated *whether* a row could be updated but not *which columns* — fixed with a `BEFORE UPDATE` trigger (`app.prevent_validation_run_identity_change`) that rejects changes to `project_id`/`created_by`/`created_at` and blocks reassigning `dataset_id`/`document_id` to a different non-null value; (2) `dataset_id`/`document_id` were `ON DELETE CASCADE`, meaning deleting a dataset silently erased its validation history — changed to `ON DELETE SET NULL` so the historical record survives. Verified live (`tests/db/004_validation_hardening.sql`, 4/4 passing).

## Schema mapping data (Sprint 2 Part 3)
`schema_mapping_runs`/`schema_mapping_results` RLS follows the identical pattern: any project member reads, only editor/owner (or org owner/admin) writes. The same identity-protection-trigger pattern from the validation hardening above was built into `schema_mapping_runs`/`schema_mapping_results` from day one.

## Human review data (Sprint 2 Part 4, ADR-0015)
`mapping_reviews` is insert-only for every role: any project member reads the audit trail; only editor/owner (or org owner/admin) can record a decision; **no UPDATE or DELETE policy exists for anyone**, including the row's own creator — verified live (`tests/db/006_human_review_rls.sql`: attempting either affects 0 rows, same silent-filter behavior as ADR-0008). A `BEFORE INSERT` trigger (`app.validate_mapping_review_target`) additionally checks that a review's `project_id` actually matches the `project_id` of the `schema_mapping_result` it targets — without this, an editor could satisfy the RLS check with their own project's id while writing an audit row against a different project's mapping result. `reviewer_id` defaults to `auth.uid()` at the database level, so the API never has to assert caller identity itself.

## Canonical data (Sprint 3 Part 1, ADR-0016)
Every canonical table follows the exact same insert-only pattern: any project member reads, only editor/owner (or org owner/admin) writes, **no UPDATE or DELETE policy for anyone** (verified live, `tests/db/007_canonical_data_rls.sql`). A `BEFORE INSERT` trigger (`app.validate_canonical_provenance`, and a lighter dataset-scoped variant for `canonical_coordinates`) blocks the same cross-project citation attack the human-review trigger closes — a row cannot claim `project_id = A` while citing a `schema_mapping_result`/`dataset` that actually belongs to project B. The qualified-assay invariant (`is_qualified = true` requires `censoring_type is not null and value_numeric is null`) is enforced by a table CHECK constraint, not just the materialization engine's Python logic — confirmed live by a test that a hand-crafted INSERT violating it is rejected by Postgres itself, independent of the application code.

## Project memory & provenance (Sprint 3 Part 2, hardened Phase A, ADR-0017/0018) — ✅ LIVE-APPLIED (2026-09-18)
`project_memory_entries`/`memory_provenance_links` are the strictest immutability level in the schema: **no UPDATE policy exists at all**, for any role, not even project owner. **Hardened**: `UNIQUE(supersedes_entry_id)` + `CHECK(supersedes_entry_id <> id)` guarantee lineage is strictly linear (one successor per entry, no self-reference) — a data-modeling mistake that would otherwise require guessing "which branch is current" is now rejected by the database itself at INSERT time. `memory_provenance_links` enforces `CHECK (num_nonnulls(15 columns) = 1)`. Two triggers close cross-project gaps: `validate_memory_entry_supersedes` (also validates the version-number sequence) and `validate_memory_provenance_link`. A `derived_fact` entry's evidence requirement is enforced by a deferred constraint trigger, checked at transaction COMMIT. Migrations `0010`/`0011` are prepared and tested against pgTAP but **have not been applied to the real Geonerva Supabase project**.

## Evidence & uncertainty (Sprint 3 Part 3, ADR-0018) — ✅ LIVE-APPLIED (2026-09-18)
`evidence` follows the exact same immutability class as `project_memory_entries`: no UPDATE/DELETE for any role, linear-lineage versioning enforced the same way (`evidence_one_successor` UNIQUE, `evidence_no_self_supersede` CHECK). `evidence_provenance_links` mirrors `memory_provenance_links`'s pattern as a genuinely separate table (not a shared polymorphic owner — see ADR-0018) with its own `CHECK(num_nonnulls(14 columns)=1)`. `evidence_conflicts` requires `evidence_id_a <> evidence_id_b` and a same-project trigger check on both referenced evidence rows. `uncertainty_assessments` enforces `CHECK(num_nonnulls(evidence_id, project_memory_entry_id)=1)` for its subject and `CHECK(state='known' OR source IS NOT NULL)` for its reasoning requirement. All four tables: any project member reads, only editor/owner (or org owner/admin) writes, no new authorization pattern — same `app.*` helpers as every table since Sprint 1.

## GIS / spatial (Sprint 3 Part 4, ADR-0019) — ✅ LIVE-APPLIED (2026-09-19)
Same RLS pattern as everything else — any project member reads, only editor/owner (or org owner/admin) writes, no UPDATE/DELETE for any role on `canonical_coordinate_geometries` (append-only). `canonical_spatial_objects` keeps its Part 1 select/insert policies unchanged — the new columns added in `0012` are covered automatically since RLS is table-scoped, not column-scoped. Two new provenance-consistency triggers (`validate_spatial_object_provenance`, `validate_coordinate_geometry_provenance`) close the same class of cross-project citation gap as every prior Part. The three GeoJSON read views (`gis_sample_points`, `gis_drillhole_collars`, `gis_spatial_objects`) carry no RLS policy of their own — `WITH (security_invoker = true)` makes Postgres evaluate the underlying tables' RLS as the querying user for every view query, which is the only thing that makes a view safe here; omitting it would let the view's owner-level privileges silently bypass tenant isolation.

## Scientific profile (Sprint 4 Part 1, ADR-0020) — ⚠️ NOT APPLIED
`project_scientific_profiles` has the same immutability class as memory/evidence: select for project members, insert for editor/owner/org admin, no UPDATE/DELETE. `CHECK (supersedes_profile_id IS NOT NULL OR version = 1)` closes a gap in the supersession trigger (it returns early when there is no predecessor). `project_data_inventory` is `security_invoker = true`, so it inherits the RLS of every table it counts. Unverified: `tests/db/011` has never been executed.

## Target intelligence (Sprint 4 Part 2 draft, ADR-0021) — ⚠️ NOT APPLIED
Same RLS pattern as other derived tables: select for project members and org owner/admin, insert for project owner/editor and org owner/admin, no UPDATE/DELETE. Triggers (SECURITY DEFINER, raise-only) enforce same-project references for versions, lifecycle events, links, evidence and geometry; the root-version invariant is a CHECK from the start. `create_exploration_target()` is SECURITY INVOKER, so RLS still applies to every insert it performs. Unverified: `tests/db/012` has never been run.

## Known gaps
- Suspected (unverified): `0010`'s deferred constraint triggers require a `derived_fact` entry to have a provenance link *at commit*, but `app/routers/memory.py` inserts the entry and its links in separate requests (separate PostgREST transactions), which would make creating a `derived_fact` through the API fail.
- The live triggers `app.validate_memory_entry_supersedes` (`0010`) and `app.validate_evidence_supersedes` (`0011`) skip the version check when `supersedes_* IS NULL`, so a root record can carry any version ≥ 1. Needs a separately approved hardening migration.
- `status` columns on versioned tables are never updated (no UPDATE policy): "current" must be computed from the lineage, not read from `status`.

## Audit
- The `audit_logs` table and its RLS policies (select/insert only) exist (`0001`), but **no code writes to it yet**. Today the audit trail is structural: pipeline tables are insert-only (validation results, mapping reviews, canonical data, memory, evidence, uncertainty, profiles) and every record carries actor/time columns. Writing `audit_logs` for sensitive actions (deletion, regulatory submission) remains planned work.

## Input validation & file safety
- Uploads are size-capped (50 MB, `max_upload_size_bytes`) and extension-checked at ingestion; the validation engine refuses synchronous validation above 20 MB.
- **Current state:** validation runs inline in the API request path (download from storage, parse with pandas). Isolated worker processes for untrusted files (PDF/CAD/GIS) are the intended design (`services/workers` is empty) and are **not implemented**.

## Rate limiting
- **Not implemented.** There is no rate-limiting middleware in `services/api/app/main.py`.
