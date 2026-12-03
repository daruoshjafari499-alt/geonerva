# Mining Intelligence Platform

AI infrastructure for mining exploration, geological intelligence, decision support, and project development.

This is an intelligence and orchestration layer **above** specialized mining software (QGIS, ArcGIS, Leapfrog, Datamine, Micromine, Vulcan, GOCAD, etc.), not a replacement for them. It turns fragmented mining data into evidence, targets, and explainable next-best-action recommendations.

## Status

Snapshot after the local completion and GitHub integration of Sprint 1 through Sprint 5. Every statement below is bounded by repository evidence; local tests are not treated as Supabase runtime verification.

- Sprint 1 through Sprint 5 are present in the repository. The latest local Python regression is **301/301 passing**. Focused Sprint 5 / Part 2 / Section 6 integration tests are **21/21 passing**.
- Backend compile/import and route registration pass with **64 registered routes**. The Next.js production build passes, including its internal lint and TypeScript validity checks. The standalone `next lint` command is not independently runnable because the project has no ESLint configuration and Next.js opens an interactive setup prompt.
- Migration files `0001` through `0015` exist in `infra/supabase/migrations/`. Repository history documents `0001` through `0012` as previously applied to the real GeoNerva Supabase project. Migrations `0013`, `0014` and `0015` are present locally but are **not documented as applied** and were not executed during Sprint 5 stabilization.
- Sprint 5 provides project management, tabular ingestion, validation, deterministic schema mapping, append-only human review, canonical materialization, laboratory contracts, QA/QC and comparability contracts, scientific readiness, versioned descriptive-statistics execution, a project dashboard, a GIS foundation and local Target Intelligence management.
- Target Intelligence currently supports local/API contracts for target creation, version history, lifecycle events, evidence-link add/supersede/history and explainable evidence inspection. Its database migrations and concurrency behavior remain runtime-unverified. It is **not** a prospectivity engine and does not produce resource, reserve, economic or deposit-confirmation conclusions.
- The product does not yet implement geological map/KMZ/KML ingestion, raster/ASTER processing, geological interpretation, validated prospectivity analysis, a Recommendation Engine, an AI assistant, report generation, or production-grade background workers.
- The repository is not runtime-verified end-to-end. PostgreSQL/Supabase transaction boundaries, authenticated API behavior, RLS/JWT isolation, database constraints/triggers, retry/idempotency and two-session concurrency require a controlled non-production environment. No Supabase change was made during the Sprint 5 stabilization or GitHub publication.

See [`docs/ROADMAP.md`](docs/ROADMAP.md) for the sprint record, [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for system design, and [`docs/SPRINT5_PART2_SECTION6_INTEGRATION_VALIDATION_REPORT.md`](docs/SPRINT5_PART2_SECTION6_INTEGRATION_VALIDATION_REPORT.md) for the final local validation boundary.

## Repository layout

```
/apps          Web (Next.js) and mobile (future React Native) clients
/services      API (FastAPI), AI orchestrator, background workers
/packages      Shared TypeScript types, UI kit, config, geo/mining domain libs
/integrations  Adapters for external mining software (per Capability Registry)
/docs          Architecture, data model, AI, API, security, roadmap, ADRs
/infra         Supabase migrations, Docker, deployment config
/tests         Cross-service integration & scientific validation tests
/scripts       Dev/ops scripts
```

`services/workers`, `services/ai` and `scripts/` are currently empty placeholders; `integrations/*` contain README stubs only.

## Core principle

**One brain, two languages.** The same underlying data and reasoning system serves a simple "Mine Owner Mode" and a technical "Professional Mode". Every AI conclusion is evidence-traceable, versioned, and carries explicit confidence/uncertainty — never fabricated certainty.

## Getting started

See [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) for local setup. A Supabase project is required starting Sprint 1 — see [`docs/DEVELOPMENT.md#supabase-setup`](docs/DEVELOPMENT.md#supabase-setup) for the manual steps you need to run.

## Running the tests

Python unit tests need no database and no network (stdlib `unittest`):

```
# bash
cd services/api && PYTHONPATH=. python3 -m unittest discover -s tests
# PowerShell
cd services/api; $env:PYTHONPATH="."; python -m unittest discover -s tests
```

Database tests (`tests/db/*.sql`, pgTAP) need a Supabase-compatible, **non-production** database — see [`tests/db/README.md`](tests/db/README.md) and [`docs/runbooks/nonprod-db-validation.md`](docs/runbooks/nonprod-db-validation.md). The current local 301-test result is Python-only; it does not include a live PostgreSQL/Supabase run.
