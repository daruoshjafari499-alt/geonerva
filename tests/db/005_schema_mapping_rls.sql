-- tests/db/005_schema_mapping_rls.sql
-- pgTAP suite for Sprint 2 / Part 3 (0007_schema_mapping.sql):
-- schema_mapping_runs / schema_mapping_results RLS, confirm/reject
-- workflow permissions, and identity-field protection.
--
-- Executed and passing 9/9 against the real Geonerva Supabase project on
-- 2026-09-12 -- see tests/db/README.md.

begin;
select plan(9);

create extension if not exists pgtap;

insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-0000000004a1', 'owner-a5@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000004a2', 'editor-a5@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000004a3', 'viewer-a5@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000004b1', 'owner-b5@tenant-b.test');

insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000004aa', 'Tenant A5 Org', '00000000-0000-0000-0000-0000000004a1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000004aa', '00000000-0000-0000-0000-0000000004a1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000004aa', '10000000-0000-0000-0000-0000000004aa', 'Project A5', '00000000-0000-0000-0000-0000000004a1');
insert into project_members (project_id, user_id, role) values
  ('20000000-0000-0000-0000-0000000004aa', '00000000-0000-0000-0000-0000000004a1', 'owner'),
  ('20000000-0000-0000-0000-0000000004aa', '00000000-0000-0000-0000-0000000004a2', 'editor'),
  ('20000000-0000-0000-0000-0000000004aa', '00000000-0000-0000-0000-0000000004a3', 'viewer');
insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000004bb', 'Tenant B5 Org', '00000000-0000-0000-0000-0000000004b1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000004bb', '00000000-0000-0000-0000-0000000004b1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000004bb', '10000000-0000-0000-0000-0000000004bb', 'Project B5', '00000000-0000-0000-0000-0000000004b1');
insert into datasets (id, project_id, name, format, storage_path, dataset_type)
values ('50000000-0000-0000-0000-0000000004aa', '20000000-0000-0000-0000-0000000004aa', 'seed.csv', 'csv',
        'organizations/10000000-0000-0000-0000-0000000004aa/projects/20000000-0000-0000-0000-0000000004aa/datasets/seed.csv', 'csv');

create or replace function test_as(p_user uuid) returns void as $$
begin
  perform set_config('request.jwt.claim.sub', p_user::text, true);
  perform set_config('role', 'authenticated', true);
end;
$$ language plpgsql;

-- exec_affected_rows: see ADR-0008 -- RLS-blocked UPDATE affects 0 rows,
-- it does not raise, so this is how we assert "blocked" for UPDATE.
create or replace function exec_affected_rows(p_sql text) returns int as $$
declare affected int;
begin
  execute p_sql;
  get diagnostics affected = row_count;
  return affected;
end;
$$ language plpgsql;

select test_as('00000000-0000-0000-0000-0000000004a2'); -- editor

select lives_ok(
  $$ insert into schema_mapping_runs (id, project_id, dataset_id, status)
     values ('70000000-0000-0000-0000-0000000004aa', '20000000-0000-0000-0000-0000000004aa',
             '50000000-0000-0000-0000-0000000004aa', 'completed') $$,
  'Editor can create a schema_mapping_run'
);

select lives_ok(
  $$ insert into schema_mapping_results (id, schema_mapping_run_id, project_id, source_field, canonical_field,
             mapping_method, confidence, reason)
     values ('80000000-0000-0000-0000-0000000004aa', '70000000-0000-0000-0000-0000000004aa',
             '20000000-0000-0000-0000-0000000004aa', 'Sample_ID', 'sample_id',
             'exact_normalized_alias', 'high', 'exact alias match') $$,
  'Editor can insert a schema_mapping_result'
);

select lives_ok(
  $$ update schema_mapping_results set status = 'confirmed', reviewed_by = '00000000-0000-0000-0000-0000000004a2'::uuid
     where id = '80000000-0000-0000-0000-0000000004aa' $$,
  'Editor can confirm a mapping result'
);

select test_as('00000000-0000-0000-0000-0000000004a3'); -- viewer

select is(
  (select count(*) from schema_mapping_results where project_id = '20000000-0000-0000-0000-0000000004aa'),
  1::bigint,
  'Viewer can read the mapping result'
);

select is(
  exec_affected_rows($$update schema_mapping_results set status = 'rejected' where id = '80000000-0000-0000-0000-0000000004aa'$$),
  0,
  'Viewer cannot reject a mapping result (0 rows affected)'
);

select throws_ok(
  $$ insert into schema_mapping_runs (project_id, dataset_id, status)
     values ('20000000-0000-0000-0000-0000000004aa', '50000000-0000-0000-0000-0000000004aa', 'pending') $$,
  null, null,
  'Viewer cannot create a schema_mapping_run'
);

select test_as('00000000-0000-0000-0000-0000000004a2'); -- editor again

select throws_ok(
  $$ update schema_mapping_results set source_field = 'Hacked_Field' where id = '80000000-0000-0000-0000-0000000004aa' $$,
  null, null,
  'Editor cannot change source_field (identity-protected)'
);

select test_as('00000000-0000-0000-0000-0000000004b1'); -- Tenant B owner

select is(
  (select count(*) from schema_mapping_runs where project_id = '20000000-0000-0000-0000-0000000004aa'),
  0::bigint,
  'Tenant B owner cannot see Tenant A5 schema_mapping_runs'
);

select is(
  (select count(*) from schema_mapping_results where project_id = '20000000-0000-0000-0000-0000000004aa'),
  0::bigint,
  'Tenant B owner cannot see Tenant A5 schema_mapping_results'
);

select * from finish();
rollback;
