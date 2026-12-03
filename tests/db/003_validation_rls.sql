-- tests/db/003_validation_rls.sql
-- pgTAP suite for Sprint 2 / Part 2 (0005_validation_foundation.sql):
-- validation_runs / validation_results RLS.
--
-- Executed and passing 9/9 against the real Geonerva Supabase project on
-- 2026-09-12 -- see tests/db/README.md for the run log.

begin;
select plan(9);

create extension if not exists pgtap;

insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-0000000002a1', 'owner-a3@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000002a2', 'editor-a3@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000002a3', 'viewer-a3@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000002b1', 'owner-b3@tenant-b.test');

insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000002aa', 'Tenant A3 Org', '00000000-0000-0000-0000-0000000002a1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000002aa', '00000000-0000-0000-0000-0000000002a1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000002aa', '10000000-0000-0000-0000-0000000002aa', 'Project A3', '00000000-0000-0000-0000-0000000002a1');
insert into project_members (project_id, user_id, role) values
  ('20000000-0000-0000-0000-0000000002aa', '00000000-0000-0000-0000-0000000002a1', 'owner'),
  ('20000000-0000-0000-0000-0000000002aa', '00000000-0000-0000-0000-0000000002a2', 'editor'),
  ('20000000-0000-0000-0000-0000000002aa', '00000000-0000-0000-0000-0000000002a3', 'viewer');

insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000002bb', 'Tenant B3 Org', '00000000-0000-0000-0000-0000000002b1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000002bb', '00000000-0000-0000-0000-0000000002b1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000002bb', '10000000-0000-0000-0000-0000000002bb', 'Project B3', '00000000-0000-0000-0000-0000000002b1');

insert into datasets (id, project_id, name, format, storage_path, dataset_type)
values ('50000000-0000-0000-0000-0000000002aa', '20000000-0000-0000-0000-0000000002aa', 'seed.csv', 'csv',
        'organizations/10000000-0000-0000-0000-0000000002aa/projects/20000000-0000-0000-0000-0000000002aa/datasets/seed.csv', 'csv');

create or replace function test_as(p_user uuid) returns void as $$
begin
  perform set_config('request.jwt.claim.sub', p_user::text, true);
  perform set_config('role', 'authenticated', true);
end;
$$ language plpgsql;

-- Editor creates a validation run + result in their own project

select test_as('00000000-0000-0000-0000-0000000002a2');

select lives_ok(
  $$ insert into validation_runs (id, project_id, dataset_id, validation_type, status)
     values ('60000000-0000-0000-0000-0000000002aa', '20000000-0000-0000-0000-0000000002aa',
             '50000000-0000-0000-0000-0000000002aa', 'structural', 'passed') $$,
  'Editor can create a validation_run for their project'
);

select lives_ok(
  $$ insert into validation_results (project_id, validation_run_id, severity, category, rule_code, message)
     values ('20000000-0000-0000-0000-0000000002aa', '60000000-0000-0000-0000-0000000002aa',
             'warning', 'coordinate', 'CRS_NOT_DECLARED', 'CRS is not declared') $$,
  'Editor can insert a validation_result'
);

-- Viewer: read-only

select test_as('00000000-0000-0000-0000-0000000002a3');

select is(
  (select count(*) from validation_runs where project_id = '20000000-0000-0000-0000-0000000002aa'),
  1::bigint, 'Viewer can read the validation_run'
);

select is(
  (select count(*) from validation_results where project_id = '20000000-0000-0000-0000-0000000002aa'),
  1::bigint, 'Viewer can read the validation_result'
);

select throws_ok(
  $$ insert into validation_runs (project_id, dataset_id, validation_type, status)
     values ('20000000-0000-0000-0000-0000000002aa', '50000000-0000-0000-0000-0000000002aa', 'file', 'pending') $$,
  null, null, 'Viewer cannot create a validation_run'
);

select throws_ok(
  $$ insert into validation_results (project_id, validation_run_id, severity, category, rule_code, message)
     values ('20000000-0000-0000-0000-0000000002aa', '60000000-0000-0000-0000-0000000002aa',
             'info', 'file', 'X', 'x') $$,
  null, null, 'Viewer cannot insert a validation_result'
);

-- Cross-org / cross-project isolation

select test_as('00000000-0000-0000-0000-0000000002b1');

select is(
  (select count(*) from validation_runs where project_id = '20000000-0000-0000-0000-0000000002aa'),
  0::bigint, 'Tenant B owner cannot see Tenant A3 validation_runs'
);

select is(
  (select count(*) from validation_results where project_id = '20000000-0000-0000-0000-0000000002aa'),
  0::bigint, 'Tenant B owner cannot see Tenant A3 validation_results'
);

select throws_ok(
  $$ insert into validation_runs (project_id, dataset_id, validation_type, status)
     values ('20000000-0000-0000-0000-0000000002aa', '50000000-0000-0000-0000-0000000002aa', 'file', 'pending') $$,
  null, null, 'Tenant B owner cannot create a validation_run in Tenant A3 project'
);

select * from finish();
rollback;
