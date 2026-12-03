# Runbook: validating migrations 0001–0013 and `tests/db/011` in a NON-production database

**Status of this runbook: written, NOT EXECUTED.** No genuine non-production PostgreSQL/PostGIS/pgTAP environment has been available to the author (see "Why this was blocked"). Commands below are untested.

## Hard safety rule
The production project is `qpmvesssdatvcjtiigsp` ("Geonerv", ap-south-1). **Never point any command below at it.** Before the first migration, confirm the target's project ref / host differs from that ref. Never paste database passwords, service-role keys or access tokens into logs or reports.

## What the target database must provide
The chain is not plain PostgreSQL: it needs the Supabase platform pieces too.

| Requirement | Needed by |
|---|---|
| extensions `uuid-ossp`, `postgis`, `vector` | `0001_init.sql` |
| extension `pgtap` | every `tests/db/*.sql` (`create extension if not exists pgtap`) |
| schema `auth` with `auth.users` and `auth.uid()` | 0001, 0002, 0004, 0005, 0007–0013 |
| schema `storage` (`storage.buckets`, `storage.objects`, `storage.foldername()`) | 0004 (private bucket + path-scoped policies) |
| role `authenticated` | 7 policies/grants; the tests `set role authenticated` |

A bare local PostgreSQL does **not** satisfy the `auth`/`storage` rows without hand-written shims; shims would make a green result less trustworthy. Prefer a real Supabase target.

## Option A — local Supabase stack (needs Docker + Supabase CLI; neither exists in the authoring sandbox)
```bash
mkdir /tmp/geonerva-nonprod && cd /tmp/geonerva-nonprod
supabase init
cp <repo>/infra/supabase/migrations/*.sql supabase/migrations/
mkdir -p supabase/tests/database && cp <repo>/tests/db/*.sql supabase/tests/database/
supabase start
supabase db reset          # applies 0001 → 0013 in order on a clean database
supabase test db           # runs every pgTAP file, including 011 (expects 1..37)
```
If the CLI rejects the short numeric prefixes (`0001_init.sql`), copy each file with a timestamp prefix that preserves order (`20260101000001_init.sql`, …).

## Option B — separate temporary hosted Supabase project (needs the owner's explicit cost agreement)
The organization quote was **$0/month** (`get_cost`, project, org `hyvnathamyrwvbhaaphb`). Creating it requires `confirm_cost`, which the tool permits only after the user explicitly agrees to the quoted cost. Then: create the project, wait for `ACTIVE_HEALTHY`, verify its ref is not `qpmvesssdatvcjtiigsp`, apply the thirteen files one at a time in numeric order, run `011` inside its own `begin … rollback`, confirm zero leftover rows, and pause/delete the project when finished.

## Pass criteria
1. Each of 0001–0013 applies without error, in order, on an empty database.
2. `tests/db/011_scientific_profile.sql` reports `1..37` and 37 `ok`.
3. Earlier files (`tests/db/001`–`010`) still pass on the same database (proves 0013 did not break earlier contracts).
4. `pg_class.reloptions` of `project_data_inventory` contains `security_invoker=true`.
5. After the run, no organization/project/user/profile fixture rows remain.

## Why this was blocked (Sprint 4 Part 2, Phase 0)
- Local PostgreSQL: absent; no network to install it (`apt`/`pip` cannot resolve hosts); no Docker, no Supabase CLI, no `pg_prove`.
- Existing dedicated dev/staging Supabase project: none exists; the only project visible is production.
- Temporary hosted project: `create_project` demands a cost-confirmation ID that may only be issued after explicit user agreement to the quoted cost.
