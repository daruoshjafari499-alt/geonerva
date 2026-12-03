-- tests/db/001_tenant_isolation_and_roles.sql
-- pgTAP suite for the RLS/role model in 0001_init.sql + 0002_rls_hardening.sql
-- (+ 0003_rls_fixes.sql). Executed and passing 14/14 against the real
-- Geonerv Supabase project on 2026-09-12 -- see tests/db/README.md for the
-- run log and how to re-run it.
--
-- Note on RLS + UPDATE/DELETE: a USING clause that excludes a row makes
-- Postgres silently affect 0 rows -- it does NOT raise an exception. The
-- first draft of this suite used throws_ok() for blocked UPDATE/DELETE and
-- failed 4/14 for exactly that reason (the RLS was correct; the test's
-- expectation was wrong). Fixed below with exec_affected_rows(), which runs
-- the statement and returns its row count via GET DIAGNOSTICS.

begin;
select plan(14);

create extension if not exists pgtap;

insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-0000000000a1', 'owner-a@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000000a2', 'editor-a@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000000a3', 'viewer-a@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000000b1', 'owner-b@tenant-b.test'),
  ('00000000-0000-0000-0000-0000000000c1', 'outsider-c@nowhere.test');

insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-00000000000a', 'Tenant A Org', '00000000-0000-0000-0000-0000000000a1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-0000000000a1', 'owner');

insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-00000000000a', '10000000-0000-0000-0000-00000000000a', 'Project A', '00000000-0000-0000-0000-0000000000a1');
insert into project_members (project_id, user_id, role) values
  ('20000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-0000000000a1', 'owner'),
  ('20000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-0000000000a2', 'editor'),
  ('20000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-0000000000a3', 'viewer');

insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-00000000000b', 'Tenant B Org', '00000000-0000-0000-0000-0000000000b1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-00000000000b', '00000000-0000-0000-0000-0000000000b1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-00000000000b', '10000000-0000-0000-0000-00000000000b', 'Project B', '00000000-0000-0000-0000-0000000000b1');

create or replace function test_as(p_user uuid) returns void as $$
begin
  perform set_config('request.jwt.claim.sub', p_user::text, true);
  perform set_config('role', 'authenticated', true);
end;
$$ language plpgsql;

create or replace function exec_affected_rows(p_sql text) returns int as $$
declare
  affected int;
begin
  execute p_sql;
  get diagnostics affected = row_count;
  return affected;
end;
$$ language plpgsql;

-- ===== 1. Tenant isolation =====

select test_as('00000000-0000-0000-0000-0000000000a1');
select is(
  (select count(*) from projects where id = '20000000-0000-0000-0000-00000000000b'),
  0::bigint,
  'Tenant A owner cannot see Tenant B project'
);

select is(
  (select count(*) from organizations where id = '10000000-0000-0000-0000-00000000000b'),
  0::bigint,
  'Tenant A owner cannot see Tenant B organization'
);

select is(
  (select count(*) from projects where id = '20000000-0000-0000-0000-00000000000a'),
  1::bigint,
  'Tenant A owner can see own project'
);

select throws_ok(
  $$ insert into datasets (project_id, name, format, storage_path)
     values ('20000000-0000-0000-0000-00000000000b', 'x', 'csv', '/x') $$,
  null,
  null,
  'Tenant A owner cannot insert a dataset into Tenant B project (RLS blocks it)'
);

-- ===== 2. Viewer is read-only =====

select test_as('00000000-0000-0000-0000-0000000000a3');

select is(
  (select count(*) from projects where id = '20000000-0000-0000-0000-00000000000a'),
  1::bigint,
  'Viewer can read their project'
);

select throws_ok(
  $$ insert into datasets (project_id, name, format, storage_path)
     values ('20000000-0000-0000-0000-00000000000a', 'viewer-upload', 'csv', '/x') $$,
  null,
  null,
  'Viewer cannot insert a dataset'
);

select is(
  exec_affected_rows($$update projects set name = 'hacked' where id = '20000000-0000-0000-0000-00000000000a'$$),
  0,
  'Viewer update affects 0 rows (RLS-blocked)'
);

select is(
  exec_affected_rows($$delete from projects where id = '20000000-0000-0000-0000-00000000000a'$$),
  0,
  'Viewer delete affects 0 rows (RLS-blocked)'
);

-- ===== 3. Editor has intended write permissions (not delete) =====

select test_as('00000000-0000-0000-0000-0000000000a2');

select lives_ok(
  $$ insert into datasets (project_id, name, format, storage_path)
     values ('20000000-0000-0000-0000-00000000000a', 'editor-upload', 'csv', '/x') $$,
  'Editor can insert a dataset'
);

select is(
  exec_affected_rows($$delete from projects where id = '20000000-0000-0000-0000-00000000000a'$$),
  0,
  'Editor delete affects 0 rows (owner/org admin only)'
);

-- ===== 4. Owner/admin management permissions =====

select test_as('00000000-0000-0000-0000-0000000000a1');

select lives_ok(
  $$ update projects set description = 'updated by owner' where id = '20000000-0000-0000-0000-00000000000a' $$,
  'Project owner can update the project'
);

select lives_ok(
  $$ insert into project_members (project_id, user_id, role)
     values ('20000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-0000000000b1', 'viewer') $$,
  'Org/project owner can add a new project member'
);

select is(
  exec_affected_rows($$delete from project_members
     where project_id = '20000000-0000-0000-0000-00000000000a' and role = 'owner'$$),
  0,
  'Cannot delete the last remaining project owner (0 rows affected)'
);

-- ===== 5. Non-member has no visibility =====

select test_as('00000000-0000-0000-0000-0000000000c1');

select is(
  (select count(*) from datasets where project_id = '20000000-0000-0000-0000-00000000000a'),
  0::bigint,
  'Complete outsider sees zero rows from Project A datasets'
);

select * from finish();
rollback;
