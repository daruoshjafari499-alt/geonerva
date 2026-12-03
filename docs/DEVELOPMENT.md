# DEVELOPMENT.md

## Environments
`development`, `staging`, `production` — separate config/secrets per environment. Never commit `.env`; only `.env.example`.

## Local setup
There is **no root `package.json` or pnpm workspace** and no `requirements.txt`; the two apps are set up separately.
1. Web: `cd apps/web && npm install` (the web app has never been built in a verified environment).
2. API: `cd services/api && poetry install` (dependencies are in `pyproject.toml`; `fastapi`, `supabase` and `httpx` are needed by the routers but not by the unit tests).
3. Copy `.env.example` → `.env.local` (web) and `.env` (api); fill in the Supabase values.
4. Database: apply `infra/supabase/migrations/0001` … `0013` in numeric order to a **non-production** project first (see `docs/runbooks/nonprod-db-validation.md`). `0013` is not applied to any real project yet.
5. Run: `npm run dev` (web) and `uvicorn app.main:app --reload` (api) — neither has been run in a verified environment.

## Running the tests
- Python (no database, no network, stdlib `unittest`; 179 tests at the time of writing):
  - bash: `cd services/api && PYTHONPATH=. python3 -m unittest discover -s tests`
  - PowerShell: `cd services/api; $env:PYTHONPATH="."; python -m unittest discover -s tests`
- Database (pgTAP, `tests/db/*.sql`): needs a Supabase-compatible database — see `tests/db/README.md`. Never run them against production.
- Declared Python target is pandas `^2.2.0`; the unit tests were last executed against pandas 3.0.6.

## Supabase setup — historical (Sprint 1; a project already exists)

**SUPABASE SETUP REQUIRED NOW.** The schema/migration/RLS/storage/auth design is complete (`DATA_MODEL.md`, `SECURITY.md`) and Sprint 1 foundation code assumes a real project. Please do the following manually:

1. Go to supabase.com → New Project.
2. Name: e.g. `mining-intelligence-platform` (or your preferred name).
3. Organization: your Supabase org (create one if needed).
4. Database region: pick the region closest to your primary users/team.
5. Set a strong database password and store it securely (password manager) — do not send it in chat or commit it anywhere.
6. Once created, in the SQL editor enable extensions:
   ```sql
   create extension if not exists postgis;
   create extension if not exists vector;
   ```
7. In Project Settings → API, copy:
   - `Project URL`
   - `anon public key`
   - `service_role key` (server-side only, never in frontend)
8. Put these into `.env.local` (web, anon key only) and `.env` (api, service role key) using the variable names in `.env.example` — never commit either file.
9. (Historical) The initial migrations were applied to the existing project long ago; for new environments follow the *Local setup* section above.

Note: the `service_role` key is currently **not used by any code** (`app/core/config.py` only declares it); the API acts as the signed-in user through RLS.

## Sprint report format (after every sprint)
1. What was built
2. Files created / changed
3. Database changes
4. API changes
5. Tests
6. Known limitations
7. Next sprint
8. Manual actions required from user (accounts, keys, approvals)
