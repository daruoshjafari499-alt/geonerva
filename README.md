# Mining Intelligence Platform

AI infrastructure for mining exploration, geological intelligence, decision support, and project development.

This is an intelligence and orchestration layer **above** specialized mining software (QGIS, ArcGIS, Leapfrog, Datamine, Micromine, Vulcan, GOCAD, etc.), not a replacement for them. It turns fragmented mining data into evidence, targets, and explainable next-best-action recommendations.

## Status

Snapshot — every statement below was checked against the repository, not taken from earlier reports:

- Sprints 1–3 and Sprint 4 exist as code, migrations (`0001`–`0015`, with `0013`–`0015` still unapplied) and tests. The product is **not runtime-verified end-to-end yet**: the local web app has sign-in and a Target Intelligence management surface, but Supabase runtime and concurrent PostgreSQL validation remain pending.
- Migrations `0001`–`0012` are recorded as applied to the single real Supabase project; `0013` is **not applied**.
- 230 Python `unittest` tests pass (domain logic and mocked Router behavior). The API imports and the web UI production build successfully in the local audit environment, but Supabase runtime, pgTAP, and two-session concurrency validation still require a non-production database.
- Target Intelligence domain logic, real API calls, history endpoints, and prepared atomic append RPCs are implemented locally. The current UI supports target creation, version history, lifecycle timeline, evidence-link add/supersede/history, and explainable inspection. Prospectivity analysis, the AI assistant and reporting are **not implemented**.

See `docs/ROADMAP.md` for the sprint-by-sprint record and `docs/ARCHITECTURE.md` for the system design.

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

See `docs/DEVELOPMENT.md` for local setup. A Supabase project is required starting Sprint 1 — see `docs/DEVELOPMENT.md#supabase-setup` for the manual steps you need to run.

## Running the tests

Python unit tests need no database and no network (stdlib `unittest`):

```
# bash
cd services/api && PYTHONPATH=. python3 -m unittest discover -s tests
# PowerShell
cd services/api; $env:PYTHONPATH="."; python -m unittest discover -s tests
```

Database tests (`tests/db/*.sql`, pgTAP) need a Supabase-compatible, **non-production** database — see `tests/db/README.md` and `docs/runbooks/nonprod-db-validation.md`.
