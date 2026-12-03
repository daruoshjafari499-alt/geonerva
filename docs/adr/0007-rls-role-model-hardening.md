# ADR-0007: Full CRUD RLS via non-recursive SECURITY DEFINER role helpers

**Decision**: All Sprint 1 tables get complete SELECT/INSERT/UPDATE/DELETE RLS policies (not SELECT-only as in 0001). Role checks (org: owner/admin/member; project: owner/editor/viewer) are centralized in `app.*` SQL functions marked `SECURITY DEFINER`, so policies call a function instead of sub-querying the membership tables directly — avoiding recursive policy evaluation. Org owner/admin can manage/view every project in their org even without an explicit `project_members` row. A guard blocks removing the last remaining owner from an org or project.

**Context**: Sprint 1 Finalization directive required DB-level enforcement (not just FastAPI), strict tenant isolation, read-only viewers, and explicitly asked to avoid recursive RLS policies — using reusable helper functions.

**Alternatives**: Inline subqueries against `organization_members`/`project_members` directly in each policy (what 0001 did for SELECT) — rejected for INSERT/UPDATE/DELETE because a policy on `project_members` that subqueries `project_members` risks recursive evaluation and is harder to audit consistently across 6+ tables. `SECURITY DEFINER` functions centralize the logic once and are the standard Postgres/Supabase pattern for this exact problem.

**Consequences**: Bootstrap inserts (creating your first org/project and becoming its owner) need a special-cased policy branch, since the creator has no membership row yet — implemented via `created_by = auth.uid()` checks on `organizations`/`projects` plus a "no owner exists yet" guard. This bootstrap path is the main added complexity and is covered by the pgTAP suite in `tests/db/`.
