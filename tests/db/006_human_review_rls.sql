-- tests/db/006_human_review_rls.sql
-- pgTAP suite for Sprint 2 / Part 4 (0008_human_review.sql):
-- mapping_reviews append-only RLS, cross-project guard trigger, and history
-- preservation (multiple review events never overwrite each other).
--
-- Executed and passing 10/10 against the real Geonerva Supabase project on
-- 2026-09-13 -- see tests/db/README.md.

begin;
select plan(10);

create extension if not exists pgtap;

insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-0000000005a1', 'owner-a6@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000005a2', 'editor-a6@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000005a3', 'viewer-a6@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000005b1', 'owner-b6@tenant-b.test');

insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000005aa', 'Tenant A6 Org', '00000000-0000-0000-0000-0000000005a1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000005aa', '00000000-0000-0000-0000-0000000005a1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000005aa', '10000000-0000-0000-0000-0000000005aa', 'Project A6', '00000000-0000-0000-0000-0000000005a1');
insert into project_members (project_id, user_id, role) values
  ('20000000-0000-0000-0000-0000000005aa', '00000000-0000-0000-0000-0000000005a1', 'owner'),
  ('20000000-0000-0000-0000-0000000005aa', '00000000-0000-0000-0000-0000000005a2', 'editor'),
  ('20000000-0000-0000-0000-0000000005aa', '00000000-0000-0000-0000-0000000005a3', 'viewer');
insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000005bb', 'Tenant B6 Org', '00000000-0000-0000-0000-0000000005b1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000005bb', '00000000-0000-0000-0000-0000000005b1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000005bb', '10000000-0000-0000-0000-0000000005bb', 'Project B6', '00000000-0000-0000-0000-0000000005b1');
insert into datasets (id, project_id, name, format, storage_path, dataset_type)
values ('50000000-0000-0000-0000-0000000005aa', '20000000-0000-0000-0000-0000000005aa', 'seed.csv', 'csv',
        'organizations/10000000-0000-0000-0000-0000000005aa/projects/20000000-0000-0000-0000-0000000005aa/datasets/seed.csv', 'csv');
insert into schema_mapping_runs (id, project_id, dataset_id, status)
values ('70000000-0000-0000-0000-0000000005aa', '20000000-0000-0000-0000-0000000005aa',
        '50000000-0000-0000-0000-0000000005aa', 'completed');
insert into schema_mapping_results (id, schema_mapping_run_id, project_id, source_field, canonical_field,
           mapping_method, confidence, reason)
values ('80000000-0000-0000-0000-0000000005aa', '70000000-0000-0000-0000-0000000005aa',
        '20000000-0000-0000-0000-0000000005aa', 'Sample_ID', 'sample_id', 'exact_normalized_alias', 'high', 'exact alias');
insert into schema_mapping_runs (id, project_id, status)
values ('70000000-0000-0000-0000-0000000005bb', '20000000-0000-0000-0000-0000000005bb', 'completed');
insert into schema_mapping_results (id, schema_mapping_run_id, project_id, source_field,
           mapping_method, confidence, reason)
values ('80000000-0000-0000-0000-0000000005bb', '70000000-0000-0000-0000-0000000005bb',
        '20000000-0000-0000-0000-0000000005bb', 'Other_Field', 'unresolved', 'low', 'no match');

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

select test_as('00000000-0000-0000-0000-0000000005a2'); -- editor

select lives_ok(
  $$ insert into mapping_reviews (schema_mapping_result_id, project_id, decision, reason)
     values ('80000000-0000-0000-0000-0000000005aa', '20000000-0000-0000-0000-0000000005aa', 'approve', 'looks right') $$,
  'Editor can record an approve review'
);

select lives_ok(
  $$ insert into mapping_reviews (schema_mapping_result_id, project_id, decision, reason)
     values ('80000000-0000-0000-0000-0000000005aa', '20000000-0000-0000-0000-0000000005aa', 'reject', 'changed my mind') $$,
  'Editor can record a second, later reject review (does not overwrite the first)'
);

select is(
  (select count(*) from mapping_reviews where schema_mapping_result_id = '80000000-0000-0000-0000-0000000005aa'),
  2::bigint,
  'Both review events exist -- history was not overwritten'
);

select is(
  (select canonical_field from schema_mapping_results where id = '80000000-0000-0000-0000-0000000005aa'),
  'sample_id',
  'Original mapping result canonical_field is unchanged after reviews'
);

select throws_ok(
  $$ insert into mapping_reviews (schema_mapping_result_id, project_id, decision)
     values ('80000000-0000-0000-0000-0000000005bb', '20000000-0000-0000-0000-0000000005aa', 'approve') $$,
  null, null,
  'Editor cannot attach own project_id to a review targeting another project''s mapping result'
);

select is(
  exec_affected_rows($$update mapping_reviews set decision = 'reject'
     where id = (select id from mapping_reviews where schema_mapping_result_id = '80000000-0000-0000-0000-0000000005aa' limit 1)$$),
  0,
  'No one can update a review event (0 rows affected, no UPDATE policy)'
);

select is(
  exec_affected_rows($$delete from mapping_reviews
     where id = (select id from mapping_reviews where schema_mapping_result_id = '80000000-0000-0000-0000-0000000005aa' limit 1)$$),
  0,
  'No one can delete a review event (0 rows affected, no DELETE policy)'
);

select test_as('00000000-0000-0000-0000-0000000005a3'); -- viewer

select is(
  (select count(*) from mapping_reviews where project_id = '20000000-0000-0000-0000-0000000005aa'),
  2::bigint,
  'Viewer can read the review history'
);

select throws_ok(
  $$ insert into mapping_reviews (schema_mapping_result_id, project_id, decision)
     values ('80000000-0000-0000-0000-0000000005aa', '20000000-0000-0000-0000-0000000005aa', 'approve') $$,
  null, null,
  'Viewer cannot record a review'
);

select test_as('00000000-0000-0000-0000-0000000005b1'); -- Tenant B owner

select is(
  (select count(*) from mapping_reviews where project_id = '20000000-0000-0000-0000-0000000005aa'),
  0::bigint,
  'Tenant B owner cannot see Tenant A6 review history'
);

select * from finish();
rollback;
