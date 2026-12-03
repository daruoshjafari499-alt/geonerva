# Sprint 5 / Part 2 / Section 6
## Integrated Workflow Testing & Product Validation

**Project:** GeoNerva
**Scope:** local sandbox only
**Date:** 2026-12-03
**Status:** `COMPLETE WITH LIMITATIONS`

## 1. Executive conclusion

Section 6 is complete for local implementation and controlled synthetic integration testing. Canonical scientific hashing is explicit, deterministic and versioned as `2.0.0`; the backend is authoritative for input and parameter hashes; the Runner independently verifies the same contract; readiness blocks execution when prerequisites are not satisfied; and a controlled workflow test covers the existing domain path from project state through dashboard aggregation.

This result is **not** Runtime Database Verification and is **not** a Production Ready declaration. During the Section 6 validation run itself, no Supabase migration, schema change, data change or RPC installation was performed. The implementation was subsequently recorded in the stabilization commit `d9785e822c06250cc99050a735ccd437362ae623`, and the documentation alignment was published separately on `main`; this Git activity does not imply Supabase runtime verification.

## 2. Section 6A — canonicalization and hashing

### Implemented policy

`services/api/app/scientific_analysis/registry.py` now uses an explicit serializer and `CANONICAL_JSON_VERSION = "2.0.0"`.

- `None`, strings, booleans and integers remain distinct JSON values.
- `Decimal` must be finite, remains tagged as a Decimal, and trailing zeros are normalized according to the documented semantic-numeric policy (`0.0100` and `0.01` hash equivalently).
- Decimal remains distinct from the ordinary string `"0.01"`.
- Floats must be finite and use deterministic `repr`-based tagged representation. NaN and positive/negative Infinity are rejected explicitly.
- Timezone-aware `datetime` values are normalized to UTC ISO-8601 with `Z`.
- Naive `datetime` values are rejected; no timezone is assumed.
- Date-only values remain date-tagged values rather than timestamps.
- Mapping keys must be strings and are sorted deterministically.
- Lists and tuples are supported deterministically.
- Unsupported objects are rejected with an explicit `TypeError`; there is no `default=str` fallback in the authoritative hashing path.
- Canonical input snapshots include canonicalization version, input schema version and deterministically sorted records. Raw qualified/censored values, result status, unit, method context and provenance remain part of the snapshot.

`InputManifest.hash_schema_version` defaults to `2.0.0`, and execution provenance carries the manifest/hash information. Historical hash values are not silently reinterpreted; changing canonicalization requires an explicit version change.

### Fallback audit

The authoritative path in `registry.py`, `orchestrator.py`, `runner.py` and the Input Manifest contracts contains no `default=str` fallback. Remaining `str(...)` usages found by audit are in identifiers, grouping, error display, descriptive statistics conversion and logging-related logic, not generic scientific JSON serialization.

SHA-256 here verifies content consistency only when the input, canonicalization version and trusted execution path are controlled; it does not independently prove authenticity.

## 3. Local test results

### Focused Section 6 and adjacent scientific tests

Command:

```bash
cd services/api
PYTHONPATH=. python -m unittest -v \
  tests.test_sprint5_section6 \
  tests.test_sprint5_section4 \
  tests.test_sprint5_phase_c \
  tests.test_sprint5_algorithm_runner
```

Result: **21/21 PASS**.

The new Section 6 tests cover:

- Decimal normalization and distinction from strings.
- Finite float policy and rejection of NaN/Infinity.
- Null/zero/false distinction.
- Timezone-aware datetime normalization and naive datetime rejection.
- Unsupported object and non-string mapping-key rejection.
- Mapping and record order determinism.
- Qualified/censored/raw value preservation.
- Backend hash authority over advisory request hashes.
- Independent Runner hash verification.
- Backend blocked-readiness behavior with no result.
- Cross-project observation reference rejection.
- Qualified value/numeric mismatch rejection.
- A controlled synthetic Project → Dataset → Validation → Mapping review → Materialization → Observation Set → Laboratory Observation → QA/QC → Comparability → Readiness → Request → Algorithm discovery → Execution → Result → Trace → Review → Dashboard sequence.
- Partial persistence and duplicate retry behavior using a controlled fake client.

### Full Python regression

Command:

```bash
cd services/api
PYTHONPATH=. python -m unittest discover -s tests -p 'test_*.py' -v
```

Result: **301/301 PASS**.

### Backend compile/import/route registration

Command:

```bash
cd services/api
PYTHONPATH=. python -m compileall -q app
```

Then the application was imported and required existing routes were asserted.

Result: **PASS**; **64 routes registered**. The checked routes include scientific analysis, laboratory overview and canonical materialization. The Project Dashboard is a frontend aggregation route, not a separate `/dashboard` backend API; an initial check that assumed such an API was corrected without changing product code.

### Frontend route manifest

Commands:

```bash
python -m json.tool apps/web/public/manus-routes.json
```

and a route-presence assertion for `/projects`, `/projects/:projectId`, `/projects/:projectId/data`, `/projects/:projectId/laboratory` and `/projects/:projectId/scientific-analysis`.

Result: **PASS**.

### TypeScript and Next.js build

The frontend package has no standalone `typecheck` or `type-check` script. The attempted script lookup reported the missing scripts, after which `next build` ran its own lint and TypeScript validity checks.

Command:

```bash
cd apps/web
npm run build
```

Result: **PASS**. Next.js reported successful compilation, linting and type checking, page-data collection and static generation for all routes, including Dashboard, Data, Laboratory, Scientific Analysis and Targets.

## 4. End-to-end coverage classification

| Area | Local result | Classification |
|---|---|---|
| Canonicalization and scientific hashes | Explicit version 2.0.0 and tests | IMPLEMENTED LOCALLY / TESTED LOCALLY |
| Backend-authoritative hashes | Orchestrator override test | TESTED LOCALLY |
| Runner independent verification | Changed snapshot rejection test | TESTED LOCALLY |
| Project-to-dashboard workflow | Controlled synthetic adapter/state test | MOCKED / TESTED LOCALLY |
| Laboratory anchoring | Pure validator with canonical Sample/Assay IDs | TESTED LOCALLY |
| QA/QC | Existing engines plus synthetic CRM/batch flow | TESTED LOCALLY |
| Comparability/readiness | Existing contracts and readiness integration | TESTED LOCALLY |
| Scientific execution/result/trace | Existing Orchestrator and Runner | TESTED LOCALLY |
| Human review | Existing append-only target validation | TESTED LOCALLY |
| Frontend route integration | Route manifest and production build | TESTED LOCALLY |
| PostgreSQL/Supabase persistence | Not connected in this Section 6 run | NOT RUNTIME VERIFIED |
| Authenticated API and RLS | Existing code/tests only; no live database session | NOT RUNTIME VERIFIED |
| Production configuration | Not changed or tested against production | NOT RUNTIME VERIFIED |

## 5. Failure-path validation

| Failure path | Evidence/status |
|---|---|
| Invalid dataset | Existing validation-engine regression remains passing; no canonicalization bypass introduced. Runtime upload/database path remains MOCKED/locally tested. |
| Missing mapping | Existing canonical materialization contract tests cover rejection; local only. |
| Rejected mapping | Existing materialization contract tests cover approved-mapping requirement; local only. |
| Failed materialization | Existing failure behavior is preserved and documented; runtime persistence is not atomic. |
| Cross-project Sample/Assay reference | `validate_observation_anchor` test PASS. |
| Qualified assay paired with numeric value | `validate_qualified_value` test PASS; no silent zero conversion. |
| Missing QA/QC controls | Existing QA/QC/readiness contracts and full regression PASS; live policy execution remains pending. |
| QA/QC failure | Existing readiness policy blocks by default unless policy explicitly permits warnings/failures; blocked execution test PASS. |
| Comparability not assessed/not comparable | Readiness warnings/blocking behavior tested in existing Phase C suite. |
| Readiness blocked | Runner is not invoked and no successful result is produced; test PASS. |
| Failed execution | Existing Orchestrator failure contract remains covered by regression; no fabricated result is produced. |
| Partial persistence | Fake adapter test PASS: execution insert remains before context insert failure. |
| Duplicate execution/retry | Fake adapter test PASS: retry repeats the execution insert; no local idempotency guarantee is claimed. |
| Invalid/mismatched hash | Backend override and Runner mismatch tests PASS. |
| Human review rejection | Review remains separate from execution; execution success is not treated as approval. |
| Append-only mutation | Existing immutable/versioned contracts and review tests remain PASS; live database constraints are pending. |

## 6. Project isolation and integrity

Pure project-scope validation prevents cross-project canonical references. Scientific request, execution, result, evidence and review contracts retain project identifiers, and existing project-scoped router tests remain in the 301-test regression suite.

Live PostgreSQL RLS, JWT claims, authenticated two-session behavior and database-level cross-project denial were **not** executed. They remain a required runtime validation item and must not be inferred from local unit tests.

## 7. Persistence and transaction limitation

`ScientificPersistenceRepository.persist_outcome` performs multiple independent PostgREST inserts: execution, context, traces, result and evidence references. The local fake-client test demonstrates that an earlier execution record can remain when a later context insert fails. Retrying the same operation currently repeats the execution insert; database uniqueness constraints may reject it or the exact runtime behavior may depend on the schema, but application-level idempotency is not established by this adapter.

The same limitation applies to related multi-step materialization/laboratory flows where independent inserts are used. No transaction or RPC was introduced in Section 6.

A future approved database implementation should define one atomic boundary covering the complete persistence unit, rollback behavior, retry/idempotency key, duplicate request semantics and append-only event constraints. Until that is designed, migrated and verified against PostgreSQL, multi-record production execution must remain subject to controlled rollout and runtime review.

## 8. Files changed for Section 6

- `services/api/tests/test_sprint5_section6.py` — new controlled synthetic integration, canonicalization and persistence-boundary tests.
- `services/api/app/scientific_analysis/registry.py` — explicit versioned canonicalization v2.0.0 and scientific hash policy (implemented before this validation run).
- `services/api/app/scientific_analysis/models.py` — Input Manifest hash schema version 2.0.0 (implemented before this validation run).
- `services/api/app/scientific_analysis/orchestrator.py` — backend-authoritative hash calculation (implemented before this validation run).
- `services/api/app/scientific_analysis/runner.py` — independent hash verification (implemented before this validation run).
- `services/api/tests/test_sprint5_algorithm_runner.py` and `services/api/tests/test_sprint5_phase_c.py` — formal hash fixtures aligned with v2 policy (implemented before this validation run).

No migration, RPC, Supabase schema/data change or deployment was performed. Git publication occurred after this historical validation run: the Sprint 1–5 stabilization commit was pushed first, followed by a separate documentation-alignment commit on `main`. The repository state is therefore no longer “uncommitted,” while all Supabase/runtime limitations in this report remain unchanged.

## 9. Readiness statement

GeoNerva is ready for **controlled internal testing with synthetic data** and for planning a separately authorized runtime validation. It is not yet certified for production scientific execution based solely on this local evidence. Before genuine mining data or production use, the following remain pending: real PostgreSQL/Supabase transaction behavior, RLS/JWT isolation, authenticated API testing, database constraints/triggers, retry/idempotency behavior and runtime persistence verification.

Final classification: **COMPLETE WITH LIMITATIONS**.
