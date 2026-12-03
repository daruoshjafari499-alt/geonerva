-- tests/db/007_canonical_data_rls.sql
-- pgTAP suite for Sprint 3 / Part 1 (0009_canonical_data_foundation.sql):
-- canonical entity RLS, append-only immutability, cross-project provenance
-- guard, and the qualified-assay CHECK constraint.
--
-- Executed and passing 12/12 against the real Geonerva Supabase project on
-- 2026-09-13 -- see tests/db/README.md.

begin;
select plan(12);

create extension if not exists pgtap;

insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-0000000006a1', 'owner-a7@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000006a2', 'editor-a7@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000006a3', 'viewer-a7@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000006b1', 'owner-b7@tenant-b.test');

insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000006aa', 'Tenant A7 Org', '00000000-0000-0000-0000-0000000006a1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000006aa', '00000000-0000-0000-0000-0000000006a1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000006aa', '10000000-0000-0000-0000-0000000006aa', 'Project A7', '00000000-0000-0000-0000-0000000006a1');
insert into project_members (project_id, user_id, role) values
  ('20000000-0000-0000-0000-0000000006aa', '00000000-0000-0000-0000-0000000006a1', 'owner'),
  ('20000000-0000-0000-0000-0000000006aa', '00000000-0000-0000-0000-0000000006a2', 'editor'),
  ('20000000-0000-0000-0000-0000000006aa', '00000000-0000-0000-0000-0000000006a3', 'viewer');
insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000006bb', 'Tenant B7 Org', '00000000-0000-0000-0000-0000000006b1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000006bb', '00000000-0000-0000-0000-0000000006b1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000006bb', '10000000-0000-0000-0000-0000000006bb', 'Project B7', '00000000-0000-0000-0000-0000000006b1');
insert into datasets (id, project_id, name, format, storage_path, dataset_type)
values ('50000000-0000-0000-0000-0000000006aa', '20000000-0000-0000-0000-0000000006aa', 'seed.csv', 'csv',
        'organizations/10000000-0000-0000-0000-0000000006aa/projects/20000000-0000-0000-0000-0000000006aa/datasets/seed.csv', 'csv');
insert into datasets (id, project_id, name, format, storage_path, dataset_type)
values ('50000000-0000-0000-0000-0000000006bb', '20000000-0000-0000-0000-0000000006bb', 'seedb.csv', 'csv',
        'organizations/10000000-0000-0000-0000-0000000006bb/projects/20000000-0000-0000-0000-0000000006bb/datasets/seedb.csv', 'csv');
insert into schema_mapping_runs (id, project_id, dataset_id, status)
values ('70000000-0000-0000-0000-0000000006aa', '20000000-0000-0000-0000-0000000006aa',
        '50000000-0000-0000-0000-0000000006aa', 'completed');
insert into schema_mapping_results (id, schema_mapping_run_id, project_id, source_field, canonical_field,
           mapping_method, confidence, reason)
values
  ('80000000-0000-0000-0000-0000000006aa', '70000000-0000-0000-0000-0000000006aa',
   '20000000-0000-0000-0000-0000000006aa', 'Sample_ID', 'sample_id', 'exact_normalized_alias', 'high', 'exact alias'),
  ('80000000-0000-0000-0000-0000000006ab', '70000000-0000-0000-0000-0000000006aa',
   '20000000-0000-0000-0000-0000000006aa', 'Au', 'assay.gold', 'exact_normalized_alias', 'medium', 'element symbol');
insert into schema_mapping_runs (id, project_id, dataset_id, status)
values ('70000000-0000-0000-0000-0000000006bb', '20000000-0000-0000-0000-0000000006bb',
        '50000000-0000-0000-0000-0000000006bb', 'completed');
insert into schema_mapping_results (id, schema_mapping_run_id, project_id, source_field, canonical_field,
           mapping_method, confidence, reason)
values ('80000000-0000-0000-0000-0000000006bb', '70000000-0000-0000-0000-0000000006bb',
        '20000000-0000-0000-0000-0000000006bb', 'Sample_ID', 'sample_id', 'exact_normalized_alias', 'high', 'exact alias');

create or replace function test_as(p_user uuid) returns void as $$
begin
  perform set_config('request.jwt.claim.sub', p_user::text, true);
  perform set_config('role', 'authenticated', true);
end;
$$ language plpgsql;

create or replace function exec_affected_rows(p_sql text) returns int as $$
declare affected int;
begin
  execute p_sql;
  get diagnostics affected = row_count;
  return affected;
end;
$$ language plpgsql;

select test_as('00000000-0000-0000-0000-0000000006a2'); -- editor

select lives_ok(
  $$ insert into canonical_materialization_runs (id, project_id, dataset_id, status)
     values ('90000000-0000-0000-0000-0000000006aa', '20000000-0000-0000-0000-0000000006aa',
             '50000000-0000-0000-0000-0000000006aa', 'completed') $$,
  'Editor can create a canonical_materialization_run'
);

select lives_ok(
  $$ insert into canonical_samples (id, project_id, dataset_id, schema_mapping_result_id,
             canonical_materialization_run_id, source_row_number, sample_id_raw)
     values ('a0000000-0000-0000-0000-0000000006aa', '20000000-0000-0000-0000-0000000006aa',
             '50000000-0000-0000-0000-0000000006aa', '80000000-0000-0000-0000-0000000006aa',
             '90000000-0000-0000-0000-0000000006aa', 1, 'S1') $$,
  'Editor can materialize a canonical_sample'
);

select lives_ok(
  $$ insert into canonical_assay_results (project_id, canonical_sample_id, dataset_id, schema_mapping_result_id,
             canonical_materialization_run_id, source_row_number, canonical_field, value_raw, value_numeric,
             unit, is_qualified, censoring_type)
     values ('20000000-0000-0000-0000-0000000006aa', 'a0000000-0000-0000-0000-0000000006aa',
             '50000000-0000-0000-0000-0000000006aa', '80000000-0000-0000-0000-0000000006ab',
             '90000000-0000-0000-0000-0000000006aa', 1, 'assay.gold', '<0.01', null, 'ppm', true, 'below_detection') $$,
  'Editor can materialize a qualified assay result with value_numeric=NULL'
);

select throws_ok(
  $$ insert into canonical_assay_results (project_id, canonical_sample_id, dataset_id, schema_mapping_result_id,
             canonical_materialization_run_id, source_row_number, canonical_field, value_raw, value_numeric,
             is_qualified, censoring_type)
     values ('20000000-0000-0000-0000-0000000006aa', 'a0000000-0000-0000-0000-0000000006aa',
             '50000000-0000-0000-0000-0000000006aa', '80000000-0000-0000-0000-0000000006ab',
             '90000000-0000-0000-0000-0000000006aa', 2, 'assay.gold', '<0.01', 0.01, true, 'below_detection') $$,
  null, null,
  'CHECK constraint rejects a qualified assay row that also carries a value_numeric'
);

select throws_ok(
  $$ insert into canonical_samples (project_id, dataset_id, schema_mapping_result_id,
             canonical_materialization_run_id, source_row_number, sample_id_raw)
     values ('20000000-0000-0000-0000-0000000006aa', '50000000-0000-0000-0000-0000000006aa',
             '80000000-0000-0000-0000-0000000006bb', '90000000-0000-0000-0000-0000000006aa', 1, 'HACK') $$,
  null, null,
  'Cross-project provenance guard blocks citing another project''s schema_mapping_result'
);

select is(
  (select canonical_field from schema_mapping_results where id = '80000000-0000-0000-0000-0000000006ab'),
  'assay.gold',
  'Original schema_mapping_result is unchanged after materialization'
);

select test_as('00000000-0000-0000-0000-0000000006a3'); -- viewer

select is(
  (select count(*) from canonical_samples where project_id = '20000000-0000-0000-0000-0000000006aa'),
  1::bigint,
  'Viewer can read canonical_samples'
);

select throws_ok(
  $$ insert into canonical_samples (project_id, dataset_id, schema_mapping_result_id,
             canonical_materialization_run_id, source_row_number, sample_id_raw)
     values ('20000000-0000-0000-0000-0000000006aa', '50000000-0000-0000-0000-0000000006aa',
             '80000000-0000-0000-0000-0000000006aa', '90000000-0000-0000-0000-0000000006aa', 2, 'S2') $$,
  null, null,
  'Viewer cannot materialize a canonical_sample'
);

select test_as('00000000-0000-0000-0000-0000000006a2'); -- editor

select is(
  exec_affected_rows($$update canonical_samples set sample_id_raw = 'HACKED' where id = 'a0000000-0000-0000-0000-0000000006aa'$$),
  0,
  'No one can update a canonical_samples row (0 rows affected, no UPDATE policy)'
);

select is(
  exec_affected_rows($$delete from canonical_samples where id = 'a0000000-0000-0000-0000-0000000006aa'$$),
  0,
  'No one can delete a canonical_samples row (0 rows affected, no DELETE policy)'
);

select test_as('00000000-0000-0000-0000-0000000006b1'); -- Tenant B owner

select is(
  (select count(*) from canonical_samples where project_id = '20000000-0000-0000-0000-0000000006aa'),
  0::bigint,
  'Tenant B owner cannot see Tenant A7 canonical_samples'
);

select is(
  (select count(*) from canonical_assay_results where project_id = '20000000-0000-0000-0000-0000000006aa'),
  0::bigint,
  'Tenant B owner cannot see Tenant A7 canonical_assay_results'
);

select * from finish();
rollback;
