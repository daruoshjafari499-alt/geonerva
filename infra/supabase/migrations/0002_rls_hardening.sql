-- 0002_rls_hardening.sql
-- Sprint 1 Foundation Hardening: complete RLS (SELECT/INSERT/UPDATE/DELETE),
-- org/project role enforcement at the DB layer, non-recursive helper functions.
-- Depends on: 0001_init.sql

-- ===== Bootstrap support =====
-- Needed so a user can create an org/project and become its first owner
-- without already having a membership row (chicken-and-egg problem).
alter table organizations add column if not exists created_by uuid references auth.users(id);

-- ===== Helper functions (SECURITY DEFINER: bypass RLS on membership tables
-- themselves to avoid recursive policy evaluation; each returns only a
-- role/boolean, never raw membership rows, so no data is leaked). =====

create schema if not exists app;

create or replace function app.current_org_role(p_org_id uuid)
returns text
language sql
security definer
stable
set search_path = public
as $$
  select role from organization_members
  where organization_id = p_org_id and user_id = auth.uid();
$$;

create or replace function app.is_org_member(p_org_id uuid)
returns boolean
language sql
security definer
stable
set search_path = public
as $$
  select exists (
    select 1 from organization_members
    where organization_id = p_org_id and user_id = auth.uid()
  );
$$;

create or replace function app.current_project_role(p_project_id uuid)
returns text
language sql
security definer
stable
set search_path = public
as $$
  select role from project_members
  where project_id = p_project_id and user_id = auth.uid();
$$;

create or replace function app.is_project_member(p_project_id uuid)
returns boolean
language sql
security definer
stable
set search_path = public
as $$
  select exists (
    select 1 from project_members
    where project_id = p_project_id and user_id = auth.uid()
  );
$$;

-- Org role of the user for the org that OWNS a given project (lets org
-- owner/admin manage/view all projects in their org without a separate
-- project_members row — matches the intended role model).
create or replace function app.current_project_org_role(p_project_id uuid)
returns text
language sql
security definer
stable
set search_path = public
as $$
  select om.role from organization_members om
  join projects p on p.organization_id = om.organization_id
  where p.id = p_project_id and om.user_id = auth.uid();
$$;

-- Grant execute to the roles Supabase uses for authenticated requests.
grant usage on schema app to authenticated;
grant execute on function app.current_org_role(uuid) to authenticated;
grant execute on function app.is_org_member(uuid) to authenticated;
grant execute on function app.current_project_role(uuid) to authenticated;
grant execute on function app.is_project_member(uuid) to authenticated;
grant execute on function app.current_project_org_role(uuid) to authenticated;

-- ===== Drop the Sprint-1-draft SELECT-only policies from 0001_init.sql =====

drop policy if exists org_select on organizations;
drop policy if exists org_members_select on organization_members;
drop policy if exists project_select on projects;
drop policy if exists project_members_select on project_members;
drop policy if exists project_maturity_select on project_maturity;
drop policy if exists datasets_select on datasets;
drop policy if exists documents_select on documents;
drop policy if exists audit_logs_select on audit_logs;

-- ===== organizations =====
-- org role: owner > admin > member. Only owner/admin manage the org itself.

create policy organizations_select on organizations
  for select
  using (app.is_org_member(id));

create policy organizations_insert on organizations
  for insert
  with check (auth.uid() is not null and created_by = auth.uid());
  -- App layer must, in the same request/transaction, insert the creator into
  -- organization_members with role='owner' (see organization_members_insert below).

create policy organizations_update on organizations
  for update
  using (app.current_org_role(id) in ('owner', 'admin'))
  with check (app.current_org_role(id) in ('owner', 'admin'));

create policy organizations_delete on organizations
  for delete
  using (app.current_org_role(id) = 'owner');

-- ===== organization_members =====

create policy organization_members_select on organization_members
  for select
  using (user_id = auth.uid() or app.is_org_member(organization_id));

create policy organization_members_insert on organization_members
  for insert
  with check (
    -- Bootstrap: the org creator adds themselves as owner, once.
    (
      user_id = auth.uid()
      and role = 'owner'
      and exists (select 1 from organizations o where o.id = organization_id and o.created_by = auth.uid())
      and not exists (select 1 from organization_members m where m.organization_id = organization_id and m.role = 'owner')
    )
    -- Normal path: an existing owner/admin adds a member.
    or app.current_org_role(organization_id) in ('owner', 'admin')
  );

create policy organization_members_update on organization_members
  for update
  using (app.current_org_role(organization_id) in ('owner', 'admin'))
  with check (app.current_org_role(organization_id) in ('owner', 'admin'));

create policy organization_members_delete on organization_members
  for delete
  using (
    app.current_org_role(organization_id) in ('owner', 'admin')
    -- Prevent removing the last remaining owner (avoids an orphaned org).
    and not (
      role = 'owner'
      and (select count(*) from organization_members m where m.organization_id = organization_id and m.role = 'owner') <= 1
    )
  );

-- ===== projects =====
-- project role: owner > editor > viewer. Org owner/admin can manage/view
-- every project in their org even without an explicit project_members row.

create policy projects_select on projects
  for select
  using (app.is_project_member(id) or app.current_org_role(organization_id) in ('owner', 'admin'));

create policy projects_insert on projects
  for insert
  with check (app.current_org_role(organization_id) in ('owner', 'admin') and created_by = auth.uid());

create policy projects_update on projects
  for update
  using (app.current_project_role(id) = 'owner' or app.current_org_role(organization_id) in ('owner', 'admin'))
  with check (app.current_project_role(id) = 'owner' or app.current_org_role(organization_id) in ('owner', 'admin'));

create policy projects_delete on projects
  for delete
  using (app.current_org_role(organization_id) in ('owner', 'admin'));

-- ===== project_members =====

create policy project_members_select on project_members
  for select
  using (
    user_id = auth.uid()
    or app.is_project_member(project_id)
    or app.current_project_org_role(project_id) in ('owner', 'admin')
  );

create policy project_members_insert on project_members
  for insert
  with check (
    -- Bootstrap: the project creator adds themselves as owner, once.
    (
      user_id = auth.uid()
      and role = 'owner'
      and exists (select 1 from projects p where p.id = project_id and p.created_by = auth.uid())
      and not exists (select 1 from project_members m where m.project_id = project_id and m.role = 'owner')
    )
    or app.current_project_role(project_id) = 'owner'
    or app.current_project_org_role(project_id) in ('owner', 'admin')
  );

create policy project_members_update on project_members
  for update
  using (app.current_project_role(project_id) = 'owner' or app.current_project_org_role(project_id) in ('owner', 'admin'))
  with check (app.current_project_role(project_id) = 'owner' or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy project_members_delete on project_members
  for delete
  using (
    (app.current_project_role(project_id) = 'owner' or app.current_project_org_role(project_id) in ('owner', 'admin'))
    and not (
      role = 'owner'
      and (select count(*) from project_members m where m.project_id = project_id and m.role = 'owner') <= 1
    )
  );

-- ===== project_maturity, datasets, documents =====
-- Read: any project member (incl. viewer) or org owner/admin.
-- Write (insert/update): owner/editor or org owner/admin — viewer excluded.
-- Delete: owner or org owner/admin.

create policy project_maturity_select on project_maturity
  for select
  using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy project_maturity_write on project_maturity
  for insert
  with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy project_maturity_update on project_maturity
  for update
  using (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'))
  with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy project_maturity_delete on project_maturity
  for delete
  using (app.current_project_role(project_id) = 'owner' or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy datasets_select on datasets
  for select
  using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy datasets_insert on datasets
  for insert
  with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy datasets_update on datasets
  for update
  using (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'))
  with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy datasets_delete on datasets
  for delete
  using (app.current_project_role(project_id) = 'owner' or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy documents_select on documents
  for select
  using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy documents_insert on documents
  for insert
  with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy documents_update on documents
  for update
  using (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'))
  with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy documents_delete on documents
  for delete
  using (app.current_project_role(project_id) = 'owner' or app.current_project_org_role(project_id) in ('owner', 'admin'));

-- ===== audit_logs =====
-- Append-only from the client's perspective: any project member can create
-- an entry (the API writes these, not end users directly); no update/delete
-- policy is defined for any role, so audit rows are immutable once RLS is on.

create policy audit_logs_select on audit_logs
  for select
  using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy audit_logs_insert on audit_logs
  for insert
  with check (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));

-- ===== user_profiles =====
-- Not covered by 0001's RLS enable list; add it here for completeness.

alter table user_profiles enable row level security;

create policy user_profiles_select on user_profiles
  for select
  using (id = auth.uid());

create policy user_profiles_insert on user_profiles
  for insert
  with check (id = auth.uid());

create policy user_profiles_update on user_profiles
  for update
  using (id = auth.uid())
  with check (id = auth.uid());

-- No delete policy on user_profiles: profile deletion is handled by the
-- auth.users cascade (see 0001_init.sql), not direct client deletes.
