# tests/db — RLS / role-model security tests

`001_tenant_isolation_and_roles.sql` is a pgTAP suite covering:
- Tenant A cannot read or write Tenant B's organization/project/data.
- A project viewer can read but cannot insert/update/delete.
- A project editor can insert data but cannot delete the project.
- A project/org owner can update the project, add members, and is blocked from deleting the last remaining owner.
- A user with no membership anywhere sees zero rows (default-deny works).

> Note: the "N/N combined" Python totals in the sections below are historical snapshots from when each Part was written; the current total is 179.

## Execution status: ✅ run and passing

Executed directly against the real **Geonerv** Supabase project (`qpmvesssdatvcjtiigsp`) on 2026-09-12, inside a transaction that was rolled back afterward (no fixture data — fake users, orgs, projects — was left behind; verified with a row-count check post-rollback).

**Result: 14/14 passing.**

```
1..14
ok 1 - Tenant A owner cannot see Tenant B project
ok 2 - Tenant A owner cannot see Tenant B organization
ok 3 - Tenant A owner can see own project
ok 4 - Tenant A owner cannot insert a dataset into Tenant B project (RLS blocks it)
ok 5 - Viewer can read their project
ok 6 - Viewer cannot insert a dataset
ok 7 - Viewer update affects 0 rows (RLS-blocked)
ok 8 - Viewer delete affects 0 rows (RLS-blocked)
ok 9 - Editor can insert a dataset
ok 10 - Editor delete affects 0 rows (owner/org admin only)
ok 11 - Project owner can update the project
ok 12 - Org/project owner can add a new project member
ok 13 - Cannot delete the last remaining project owner (0 rows affected)
ok 14 - Complete outsider sees zero rows from Project A datasets
```

### A bug the first run caught (in the test, not the RLS)
The first attempt used `throws_ok()` for the viewer/editor UPDATE and DELETE blocks and failed 4/14. That wasn't an RLS problem: Postgres RLS filters rows out of an `UPDATE`/`DELETE`'s `USING` clause silently — it affects 0 rows, it does not raise an exception. The suite now uses a small `exec_affected_rows()` helper (runs the statement, returns `GET DIAGNOSTICS row_count`) and asserts `0` for blocked writes instead of expecting an exception that was never going to come. Worth remembering for any future RLS test in this repo.

## `002_ingestion_rls.sql` (Sprint 2 Part 1) — ✅ run and passing 11/11

Covers the `documents`/`datasets` provenance columns, `ingestion_events`, and the `project-files` storage bucket's path-scoped RLS. Executed the same way (transaction rolled back, verified no leftover rows) on 2026-09-12:

```
1..11
ok 1 - Tenant B owner cannot see Tenant A2 documents
ok 2 - Tenant B owner cannot insert a storage object into Tenant A2 project path
ok 3 - Viewer can read the project document
ok 4 - Viewer cannot insert a dataset row
ok 5 - Viewer cannot insert an ingestion_event
ok 6 - Viewer cannot insert a storage object in their own project
ok 7 - Editor can insert a storage object in their own project
ok 8 - Editor can insert a dataset row with new provenance columns
ok 9 - Editor can insert an ingestion_event
ok 10 - Editor of Project A2 cannot insert a storage object into Project B2 path
ok 11 - Non-member sees zero ingestion_events
```

## `003_validation_rls.sql` (Sprint 2 Part 2) — ✅ run and passing 9/9

Covers `validation_runs`/`validation_results` RLS: editor can create runs/results, viewer can read but not write, cross-org/cross-project isolation holds. Executed the same way (transaction rolled back, verified no leftover rows) on 2026-09-12:

```
1..9
ok 1 - Editor can create a validation_run for their project
ok 2 - Editor can insert a validation_result
ok 3 - Viewer can read the validation_run
ok 4 - Viewer can read the validation_result
ok 5 - Viewer cannot create a validation_run
ok 6 - Viewer cannot insert a validation_result
ok 7 - Tenant B owner cannot see Tenant A3 validation_runs
ok 8 - Tenant B owner cannot see Tenant A3 validation_results
ok 9 - Tenant B owner cannot create a validation_run in Tenant A3 project
```

## `004_validation_hardening.sql` (Sprint 2 Part 3, §21) — ✅ run and passing 4/4

Covers the two hardening fixes to Part 2's schema (ADR-0013): identity-field protection on `validation_runs`, and history preservation (`SET NULL`, not `CASCADE`) when the underlying dataset is deleted. Executed on 2026-09-12:

```
1..4
ok 1 - Editor can still update status (legitimate field)
ok 2 - Editor cannot reassign dataset_id to a different dataset
ok 3 - Deleting the dataset sets validation_run.dataset_id to NULL (history preserved)
ok 4 - The validation_run row itself still exists after its dataset was deleted
```

## `012_target_intelligence.sql` (Sprint 4 Part 2 draft) — ⏸ WRITTEN, NOT RUN (migration 0014 is a draft and is not applied anywhere)

64 assertions (`plan(64)` equals the counted assertions) covering: structure and `security_invoker` views; target/version/lifecycle/link creation; linear versioning (successor uniqueness, skipped version, root version ≠ 1, self-supersede, cross-target and cross-project supersede, foreign or wrong-type geometry, uncertainty without basis or equal to 0, blank name); lifecycle transition rules (illegal, stale `from_state`, gaps, duplicate `seq`, first event, blank reason); evidence links (duplicate root, revision keeping history, foreign evidence, cross-pair supersede, bad stance/domain, blank reason); the atomic RPC (including rollback of partial inserts); append-only; viewer and cross-tenant isolation with positive controls. Rejections use `err_of()` and assert SQLSTATE **and** message. Expected codes/messages were derived by reading the migration, not from a run. Needs `0001`–`0014` on a Supabase-compatible, non-production database.

## `011_scientific_profile.sql` (Sprint 4 Part 1) — ⏸ NOT RUN (no non-production PostgreSQL/PostGIS/pgTAP environment has been available)

Covers `project_scientific_profiles` existence/columns/constraints, linear-lineage versioning (creation, correct-field persistence after supersession, self-supersede/cross-project-supersede/duplicate-successor/bad-version all rejected), append-only (no UPDATE/DELETE for any role), RLS/tenant isolation (same-project read for editor+viewer, cross-org read and insert both blocked), and `project_data_inventory` view correctness — schema shape (`columns_are`), **actual count correctness against real inserted data** (not just privacy/shape), no cross-project leakage, and `security_invoker=true`. **37 assertions** (`plan(37)` matches the actual count — an earlier version of this README said 31 while the file said `plan(32)`; both were stale).

Reviewed in Sprint 4 Part 1 Task 3 against the established test patterns in this directory; two real gaps were found and fixed: (1) profile supersession tests only checked that the INSERT didn't error, never that `version`/`supersedes_profile_id` were actually persisted correctly — two `is()` checks added; (2) the inventory view was only tested for column shape and privacy, never that a count reflects real data — a dataset is now inserted and `dataset_count` is verified to become `1`.

**Phase 0 review (Sprint 4 Part 2) — test-quality defects fixed, still NOT RUN:**
1. Every rejection assertion was `throws_ok(sql, null, null, ...)`, which passes on *any* error (a typo'd column, a missing table, a privilege error). They now go through an `err_of()` helper and assert SQLSTATE **and** message: CHECK (`23514` + constraint name), UNIQUE (`23505` + `one_successor`), trigger (`P0001` + message), RLS (`42501` + `row-level security`).
2. The cross-project-supersede test ran as a user who is not a member of project B, so RLS could also have rejected it. It now runs as `a04`, an editor in **both** projects, so only the trigger can reject it.
3. Added: dangling-predecessor rejection; row-unchanged / row-still-exists after the blocked UPDATE/DELETE; an editor of project A cannot see project B's inventory row; the project B owner's own inventory row is not polluted by project A's dataset.
4. Not covered by this file by design: the `known` vs `not_assessed` semantics and lineage-walking safety are Python logic (`services/api/tests/test_scientific_profile.py`), not database behavior.

**Not merely "not yet run" — not yet runnable at all**: migration `0013_project_scientific_profile.sql` has not been applied to the real Geonerva Supabase project, so none of the objects this suite references exist on the live database yet.

**How to run it once `0013` is approved and applied** — identical method to every other file in this directory (see below): either via the Supabase MCP connector's `execute_sql` (wrapped in `begin; ... rollback;` exactly as the file already is, so no fixture persists), or locally via `supabase db reset && supabase test db` / `pg_prove` if a Supabase CLI or local Postgres+PostGIS+pgtap environment is available (none exists in this build sandbox).

## `010_gis_foundation_rls.sql` (Sprint 3 Part 4) — ✅ run and passing 19/19

Covers `canonical_spatial_objects` extensions and `canonical_coordinate_geometries`: geometry/SRID integrity constraints (SRID-matches-geometry, complete-requires-geometry, provenance-or-human-reason), taxonomy CHECK, cross-project provenance guards (both new triggers), append-only (no UPDATE/DELETE for any role), viewer read-only, cross-org isolation, and that the `security_invoker` GeoJSON read views correctly inherit RLS rather than bypassing it. Executed against the real Geonerva Supabase project on 2026-09-19 — clean 19/19 on the first run, fixtures verified rolled back with zero leftover rows.

## Python GIS tests — ✅ run and passing 21/21 (146/146 combined with all prior Python suites)

`services/api/tests/test_gis.py` — pure logic (`app/gis/crs.py`, `app/gis/spatialize.py`, `app/gis/geojson.py`), no DB/network required:

```bash
cd services/api
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

## `009_evidence_uncertainty_rls.sql` (Sprint 3 Part 3) — ✅ run and passing 26/26

Covers `evidence`/`evidence_provenance_links`/`evidence_conflicts`/`uncertainty_assessments`: linear-lineage versioning (duplicate-successor and self-supersede both rejected), exactly-one-target/subject CHECK constraints, cross-project integrity, conflicting evidence preserved (not deleted), uncertainty source-required-unless-known, viewer read-only, append-only (no UPDATE/DELETE for any role), cross-org isolation, and that a `derived_fact` memory entry can be evidenced via the new `memory_provenance_links.evidence_id` target.

**Execution status: ✅ run and passing 26/26** against the real Geonerva Supabase project on 2026-09-18. First run caught a bug in the *test script itself* (not the schema): "Viewer can read evidence" expected 4 rows but only 3 evidence rows actually exist in the fixture (one self-supersede attempt and one duplicate-successor attempt are both correctly rejected, so they never insert) — fixed by correcting the expected count to 3 and the `plan()` declaration from 24 to 26 (the file always had 26 assertions; the plan count was a simple miscount). Re-run after the fix: clean 26/26, fixtures verified rolled back with zero leftover rows.

## `008_project_memory_provenance.sql` (Sprint 3 Part 2, hardened Phase A) — ✅ run and passing 18/18

Covers `project_memory_entries`/`memory_provenance_links`: append-only immutability (no UPDATE/DELETE for any role), versioning/supersession rules, **hardening additions**: self-supersede rejected (`project_memory_no_self_supersede` CHECK) and duplicate-successor/branching rejected (`project_memory_one_successor` UNIQUE), the `derived_fact` evidence requirement (deferred constraint), the exactly-one-provenance-target CHECK, cross-project provenance-link rejection, viewer read-only, and cross-org isolation. Executed against the real Geonerva Supabase project on 2026-09-18 — clean 18/18 on the first run, fixtures verified rolled back with zero leftover rows.

## `007_canonical_data_rls.sql` (Sprint 3 Part 1) — ✅ run and passing 12/12

Covers canonical-entity RLS (append-only, cross-org isolation, viewer read-only), the cross-project provenance-guard trigger, and — critically — the qualified-assay CHECK constraint (`is_qualified=true` requires `censoring_type is not null and value_numeric is null`) rejected via a hand-crafted INSERT independent of the Python engine. Executed on 2026-09-13:

```
1..12
ok 1 - Editor can create a canonical_materialization_run
ok 2 - Editor can materialize a canonical_sample
ok 3 - Editor can materialize a qualified assay result with value_numeric=NULL
ok 4 - CHECK constraint rejects a qualified assay row that also carries a value_numeric
ok 5 - Cross-project provenance guard blocks citing another project's schema_mapping_result
ok 6 - Original schema_mapping_result is unchanged after materialization
ok 7 - Viewer can read canonical_samples
ok 8 - Viewer cannot materialize a canonical_sample
ok 9 - No one can update a canonical_samples row (0 rows affected, no UPDATE policy)
ok 10 - No one can delete a canonical_samples row (0 rows affected, no DELETE policy)
ok 11 - Tenant B owner cannot see Tenant A7 canonical_samples
ok 12 - Tenant B owner cannot see Tenant A7 canonical_assay_results
```

## Python evidence-uncertainty tests — ✅ run and passing 25/25 (125/125 combined with all prior Python suites)

`services/api/tests/test_evidence_uncertainty.py` — pure logic (`app/evidence/versioning.py`, `app/evidence/conflicts.py`, `app/evidence/uncertainty.py`), reusing `app/common/versioning.py` and `app/common/exactly_one.py` rather than duplicating Part 2's logic:

```bash
cd services/api
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

## Python project-memory tests — ✅ run and passing 22/22 (125/125 combined with all prior Python suites at that point)

`services/api/tests/test_project_memory.py` — pure logic (`app/memory/versioning.py`, `app/memory/provenance.py`), now thin adapters over the shared `app/common/` modules; +4 tests added for Phase A hardening (self-supersede, duplicate-successor, deterministic-current-no-max-tiebreak).

## Python canonical-materialization tests — ✅ run and passing 20/20 (78/78 combined with all prior Python suites at that point)

`services/api/tests/test_canonical_materialization.py` — pure logic (`app/canonical/engine.py`, `app/canonical/censoring.py`), no DB/network required:

```bash
cd services/api
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

## `006_human_review_rls.sql` (Sprint 2 Part 4) — ✅ run and passing 10/10

Covers `mapping_reviews` append-only RLS: editor can record approve/reject events, a second later event does not overwrite the first (both persist), the original mapping result is untouched after review, nobody (any role) can update or delete a review event, a cross-project review-target trigger blocks attaching the wrong `project_id`, viewer is read-only, cross-org isolation holds. Executed on 2026-09-13:

```
1..10
ok 1 - Editor can record an approve review
ok 2 - Editor can record a second, later reject review (does not overwrite the first)
ok 3 - Both review events exist -- history was not overwritten
ok 4 - Original mapping result canonical_field is unchanged after reviews
ok 5 - Editor cannot attach own project_id to a review targeting another project's mapping result
ok 6 - No one can update a review event (0 rows affected, no UPDATE policy)
ok 7 - No one can delete a review event (0 rows affected, no DELETE policy)
ok 8 - Viewer can read the review history
ok 9 - Viewer cannot record a review
ok 10 - Tenant B owner cannot see Tenant A6 review history
```

## Python human-review-logic tests — ✅ run and passing 12/12 (58/58 combined with all prior Python suites)

`services/api/tests/test_human_review.py` — pure logic (`app/review/status.py`), no DB/network required:

```bash
cd services/api
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

Note: the FastAPI preview/review endpoints themselves (`app/routers/preview_review.py`) are **not live-tested** — `fastapi`/`httpx` could not be installed in this build sandbox (no network egress), so not even an in-process `TestClient` run was possible this time. Only the DB-free logic and the real-Supabase RLS layer above are proven; the API layer is code-complete/code-reviewed only.

## `005_schema_mapping_rls.sql` (Sprint 2 Part 3) — ✅ run and passing 9/9

Covers `schema_mapping_runs`/`schema_mapping_results` RLS: editor can create runs/results/confirm mappings, viewer can read but not confirm/reject, cross-org isolation, identity-field protection. Executed on 2026-09-12:

```
1..9
ok 1 - Editor can create a schema_mapping_run
ok 2 - Editor can insert a schema_mapping_result
ok 3 - Editor can confirm a mapping result
ok 4 - Viewer can read the mapping result
ok 5 - Viewer cannot reject a mapping result (0 rows affected)
ok 6 - Viewer cannot create a schema_mapping_run
ok 7 - Editor cannot change source_field (identity-protected)
ok 8 - Tenant B owner cannot see Tenant A5 schema_mapping_runs
ok 9 - Tenant B owner cannot see Tenant A5 schema_mapping_results
```

## Python schema-mapping-engine tests — ✅ run and passing 17/17 (46/46 combined with validation-engine tests)

`services/api/tests/test_schema_mapping.py` — same stdlib `unittest` approach as the validation engine tests:

```bash
cd services/api
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

## Python validation-engine tests — ✅ run and passing 29/29

`services/api/tests/test_validation_engine.py` — pure Python, no DB/network required. pytest could not be installed (no network egress in the build sandbox), so this uses the stdlib `unittest` runner instead:

```bash
cd services/api
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

Actually run during development; caught two real bugs before they shipped (see `docs/ROADMAP.md` Sprint 2 Part 2 entry for details): pandas mangling duplicate CSV column names, and a too-lenient "malformed file" test case.

## How to re-run it

> Never run these against a production project. The runs recorded above were executed against the project's only Supabase instance, inside `begin; … rollback;`, because no staging project existed — avoid repeating that.

The whole chain `0001` → `0013` must be applied first, in numeric order, on a **Supabase-compatible** database: it needs the `auth` and `storage` schemas, the `authenticated` role, and the extensions `uuid-ossp`, `postgis`, `vector` and `pgtap`. A plain `createdb` PostgreSQL does not provide these. Full instructions and pass criteria: `docs/runbooks/nonprod-db-validation.md`.

With a local Supabase stack (needs Docker and the Supabase CLI):
```bash
supabase db reset     # applies all migrations to a clean local database
supabase test db      # runs the pgTAP files (see the runbook for how to place them)
```
