-- tests/db/004_validation_hardening.sql
-- pgTAP suite for Sprint 2 / Part 3 §21 hardening (0006_validation_hardening.sql):
-- identity-field protection on validation_runs, and history preservation
-- (SET NULL, not CASCADE) when a dataset is deleted.
--
-- Executed and passing 4/4 against the real Geonerva Supabase project on
-- 2026-09-12 -- see tests/db/README.md.

begin;
select plan(4);

create extension if not exists pgtap;

insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-0000000003a1', 'owner-a4@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000003a2', 'editor-a4@tenant-a.test');
insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000003aa', 'Tenant A4 Org', '00000000-0000-0000-0000-0000000003a1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000003aa', '00000000-0000-0000-0000-0000000003a1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000003aa', '10000000-0000-0000-0000-0000000003aa', 'Project A4', '00000000-0000-0000-0000-0000000003a1');
insert into project_members (project_id, user_id, role) values
  ('20000000-0000-0000-0000-0000000003aa', '00000000-0000-0000-0000-0000000003a1', 'owner'),
  ('20000000-0000-0000-0000-0000000003aa', '00000000-0000-0000-0000-0000000003a2', 'editor');
insert into datasets (id, project_id, name, format, storage_path, dataset_type)
values
  ('50000000-0000-0000-0000-0000000003aa', '20000000-0000-0000-0000-0000000003aa', 'seed.csv', 'csv',
   'organizations/10000000-0000-0000-0000-0000000003aa/projects/20000000-0000-0000-0000-0000000003aa/datasets/seed.csv', 'csv'),
  ('50000000-0000-0000-0000-0000000003bb', '20000000-0000-0000-0000-0000000003aa', 'other.csv', 'csv',
   'organizations/10000000-0000-0000-0000-0000000003aa/projects/20000000-0000-0000-0000-0000000003aa/datasets/other.csv', 'csv');
insert into validation_runs (id, project_id, dataset_id, validation_type, status)
values ('60000000-0000-0000-0000-0000000003aa', '20000000-0000-0000-0000-0000000003aa',
        '50000000-0000-0000-0000-0000000003aa', 'structural', 'passed');

create or replace function test_as(p_user uuid) returns void as $$
begin
  perform set_config('request.jwt.claim.sub', p_user::text, true);
  perform set_config('role', 'authenticated', true);
end;
$$ language plpgsql;

select test_as('00000000-0000-0000-0000-0000000003a2'); -- editor

select lives_ok(
  $$ update validation_runs set status = 'warning' where id = '60000000-0000-0000-0000-0000000003aa' $$,
  'Editor can still update status (legitimate field)'
);

select throws_ok(
  $$ update validation_runs set dataset_id = '50000000-0000-0000-0000-0000000003bb'::uuid
     where id = '60000000-0000-0000-0000-0000000003aa' $$,
  null, null,
  'Editor cannot reassign dataset_id to a different dataset'
);

reset role;

delete from datasets where id = '50000000-0000-0000-0000-0000000003aa';

select is(
  (select dataset_id from validation_runs where id = '60000000-0000-0000-0000-0000000003aa'),
  null::uuid,
  'Deleting the dataset sets validation_run.dataset_id to NULL (history preserved)'
);

select is(
  (select count(*) from validation_runs where id = '60000000-0000-0000-0000-0000000003aa'),
  1::bigint,
  'The validation_run row itself still exists after its dataset was deleted'
);

select * from finish();
rollback;
