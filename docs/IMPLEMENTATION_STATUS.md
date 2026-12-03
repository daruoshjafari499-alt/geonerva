# GeoNerva implementation status

## Completed in this working copy

- Added the Target Intelligence FastAPI router and registered it in `app/main.py`.
- Added atomic target creation through the `create_exploration_target` RPC.
- Added append-only endpoints for target versions, lifecycle events, and evidence links.
- Added an explainable `/targets/{target_id}/intelligence` projection backed by the existing Fusion and Maturity domain logic. It does not produce an economic score, reserve, resource, or probability.
- Replaced the `GET /api/v1/projects` empty stub with an RLS-scoped Supabase query.
- Added CORS configuration restricted to `WEB_ORIGIN` (default `http://localhost:3000`).
- Added Frontend authentication page at `/auth` using Supabase Auth.
- Replaced the home-page placeholder with an application entry page.
- Added the Target Intelligence page at `/projects/[projectId]/targets`.
- Added mocked Router tests for atomic creation and lifecycle validation.
- Updated the API documentation and README status.

## Verification performed

- Python tests: **222 passed** using `PYTHONPATH=services/api python3 -m unittest discover -s services/api/tests`.
- Python syntax compilation: passed.
- FastAPI application import: passed after installing the declared `python-multipart` dependency.
- Next.js production build: passed, including `/auth` and `/projects/[projectId]/targets`.

## Not yet verified

- Supabase runtime behavior, RLS policies, and migrations `0013`/`0014` require a non-production Supabase-compatible database.
- pgTAP suite `tests/db/012_target_intelligence.sql` remains unexecuted.
- The real Frontend-to-API flow requires populated `.env.local`/`.env`, a running API, a Supabase project, and an authenticated user.
- Prospectivity analysis, ASTER/remote-sensing analysis, laboratory-engine interpretation, background workers, AI assistant, and report generation remain future work and are not represented as implemented.

## Safety notes

No migration was applied to a database. The working copy preserves append-only history and keeps unknown/unassessed data separate from negative findings.
