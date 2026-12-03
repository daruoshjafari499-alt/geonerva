-- tests/db/011_scientific_profile.sql
-- pgTAP suite for Sprint 4 / Part 1 (0013_project_scientific_profile.sql):
-- table/view existence, versioning integrity (linear lineage, self-supersede
-- rejection, duplicate-successor rejection, cross-project supersede
-- rejection), append-only immutability, RLS/tenant isolation,
-- project_data_inventory correctness (schema shape AND actual count
-- correctness against real data), and security_invoker on the view.
--
-- STATUS: prepared, NOT YET EXECUTABLE. Migration
-- 0013_project_scientific_profile.sql has not been applied to the real
-- Geonerva Supabase project -- every object this file references
-- (project_scientific_profiles, project_data_inventory) does not exist on
-- the live database yet. See tests/db/README.md and the Sprint 4 Part 1
-- Task 3 report for exactly how to run this once 0013 is applied.
--
-- Cleanup: the whole suite runs inside BEGIN/ROLLBACK, same convention as
-- every other file in this directory -- no fixture survives past this
-- transaction, so no explicit DELETE cleanup statements are needed.

begin;
select plan(37);

create extension if not exists pgtap;

-- ===== 1. Table / view existence =====

select has_table('public', 'project_scientific_profiles', 'project_scientific_profiles table exists');
select has_view('public', 'project_data_inventory', 'project_data_inventory view exists');

-- ===== 2. Required columns / constraints =====

select has_column('public', 'project_scientific_profiles', 'project_id', 'has project_id column');
select has_column('public', 'project_scientific_profiles', 'version', 'has version column');
select has_column('public', 'project_scientific_profiles', 'supersedes_profile_id', 'has supersedes_profile_id column');
select has_column('public', 'project_scientific_profiles', 'created_by', 'has created_by column');
select has_column('public', 'project_scientific_profiles', 'project_type', 'has project_type column');
select has_column('public', 'project_scientific_profiles', 'commodity_context', 'has commodity_context column');
select has_column('public', 'project_scientific_profiles', 'description', 'has description column');
select col_is_unique('public', 'project_scientific_profiles', 'supersedes_profile_id', 'supersedes_profile_id is UNIQUE (linear lineage)');

insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-000000000a01', 'owner-sp1@tenant-a.test'),
  ('00000000-0000-0000-0000-000000000a02', 'editor-sp1@tenant-a.test'),
  ('00000000-0000-0000-0000-000000000a03', 'viewer-sp1@tenant-a.test'),
  ('00000000-0000-0000-0000-000000000a04', 'editor-both-sp1@tenant-a.test'),
  ('00000000-0000-0000-0000-000000000b01', 'owner-sp1@tenant-b.test');

insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-00000000a1aa', 'Tenant A-SP1 Org', '00000000-0000-0000-0000-000000000a01');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-00000000a1aa', '00000000-0000-0000-0000-000000000a01', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-00000000a1aa', '10000000-0000-0000-0000-00000000a1aa', 'Project SP1-A', '00000000-0000-0000-0000-000000000a01');
insert into project_members (project_id, user_id, role) values
  ('20000000-0000-0000-0000-00000000a1aa', '00000000-0000-0000-0000-000000000a01', 'owner'),
  ('20000000-0000-0000-0000-00000000a1aa', '00000000-0000-0000-0000-000000000a02', 'editor'),
  ('20000000-0000-0000-0000-00000000a1aa', '00000000-0000-0000-0000-000000000a03', 'viewer'),
  -- a04 is an editor in BOTH projects: for the cross-project-supersede
  -- test, RLS must pass in project B so that ONLY the trigger can reject.
  ('20000000-0000-0000-0000-00000000a1aa', '00000000-0000-0000-0000-000000000a04', 'editor');
insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-00000000b1bb', 'Tenant B-SP1 Org', '00000000-0000-0000-0000-000000000b01');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-00000000b1bb', '00000000-0000-0000-0000-000000000b01', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-00000000b1bb', '10000000-0000-0000-0000-00000000b1bb', 'Project SP1-B', '00000000-0000-0000-0000-000000000b01');
insert into project_members (project_id, user_id, role) values
  ('20000000-0000-0000-0000-00000000b1bb', '00000000-0000-0000-0000-000000000a04', 'editor');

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

-- err_of: runs a statement as the CURRENT (already role-switched) user and
-- returns 'SQLSTATE|message', or 'no_error|' if it unexpectedly succeeded.
-- Why not throws_ok(sql, null, null, ...): that passes on ANY error --
-- including a typo'd column or a missing table -- so it can pass for the
-- wrong reason. Matching SQLSTATE + message proves the intended layer
-- (CHECK / UNIQUE / trigger / RLS) is the one that rejected the statement.
create or replace function err_of(p_sql text) returns text as $$
begin
  execute p_sql;
  return 'no_error|';
exception when others then
  return sqlstate || '|' || sqlerrm;
end;
$$ language plpgsql;

select test_as('00000000-0000-0000-0000-000000000a02'); -- editor

-- ===== 3. Versioning =====

select lives_ok(
  $$ insert into project_scientific_profiles (id, project_id, version, project_type)
     values ('30000000-0000-0000-0000-00000000a1aa', '20000000-0000-0000-0000-00000000a1aa', 1, 'gold exploration') $$,
  'First profile with version=1 can be created'
);

select lives_ok(
  $$ insert into project_scientific_profiles (id, project_id, version, project_type, supersedes_profile_id)
     values ('30000000-0000-0000-0000-00000000b1bb', '20000000-0000-0000-0000-00000000a1aa', 2, 'gold exploration (refined)',
             '30000000-0000-0000-0000-00000000a1aa') $$,
  'A second profile with the correct next version and supersedes_profile_id is accepted'
);

-- Gap fixed (Task 3): verify the v2 row's fields were actually stored
-- correctly, not just that the INSERT didn't error.
select is(
  (select version from project_scientific_profiles where id = '30000000-0000-0000-0000-00000000b1bb'),
  2, 'The v2 profile row persisted with version=2'
);

select is(
  (select supersedes_profile_id from project_scientific_profiles where id = '30000000-0000-0000-0000-00000000b1bb'),
  '30000000-0000-0000-0000-00000000a1aa'::uuid,
  'The v2 profile row persisted with the correct supersedes_profile_id'
);

-- Self-supersede: the BEFORE INSERT trigger fires first (the row it points
-- at does not exist yet -> P0001); the CHECK project_scientific_profiles_
-- no_self_supersede (23514) is the backstop. Either layer is acceptable;
-- anything else (or success) is a failure.
select matches(
  err_of($$ insert into project_scientific_profiles (id, project_id, version, supersedes_profile_id)
     values ('30000000-0000-0000-0000-00000000c1cc', '20000000-0000-0000-0000-00000000a1aa', 1,
             '30000000-0000-0000-0000-00000000c1cc') $$),
  '^(P0001|23514)[|]',
  'Self-supersede is rejected (trigger or CHECK)'
);

-- Cross-project supersede, run as a04 (editor in BOTH projects): RLS passes
-- for project B, so only app.validate_scientific_profile_supersedes can
-- reject this -- the assertion cannot pass for an RLS reason.
select test_as('00000000-0000-0000-0000-000000000a04');

select like(
  err_of($$ insert into project_scientific_profiles (project_id, version, supersedes_profile_id)
     values ('20000000-0000-0000-0000-00000000b1bb', 2, '30000000-0000-0000-0000-00000000a1aa') $$),
  'P0001|%different project%',
  'Superseding a profile belonging to a different project is rejected by the trigger (not by RLS)'
);

select test_as('00000000-0000-0000-0000-000000000a02'); -- back to editor of project A

select like(
  err_of($$ insert into project_scientific_profiles (project_id, version, supersedes_profile_id)
     values ('20000000-0000-0000-0000-00000000a1aa', 2, '30000000-0000-0000-0000-00000000a1aa') $$),
  '23505|%one_successor%',
  'A second successor for the same profile is rejected by the UNIQUE constraint (no branching)'
);

select like(
  err_of($$ insert into project_scientific_profiles (project_id, version, supersedes_profile_id)
     values ('20000000-0000-0000-0000-00000000a1aa', 99, '30000000-0000-0000-0000-00000000b1bb') $$),
  'P0001|%exactly one greater%',
  'An incorrect (non-sequential) version number is rejected by the trigger'
);

-- Dangling predecessor (an id that exists nowhere): rejected, never stored.
select like(
  err_of($$ insert into project_scientific_profiles (project_id, version, supersedes_profile_id)
     values ('20000000-0000-0000-0000-00000000a1aa', 3, '30000000-0000-0000-0000-00000000ffff') $$),
  'P0001|%does not exist%',
  'A supersedes_profile_id pointing at a nonexistent profile is rejected'
);

-- Confirmed defect (Final Repair review): the trigger alone skips version
-- validation entirely when supersedes_profile_id is NULL (returns early).
-- Without project_scientific_profiles_initial_version_is_one, THIS insert
-- would previously have succeeded -- a root profile with version=99.
select like(
  err_of($$ insert into project_scientific_profiles (project_id, version)
     values ('20000000-0000-0000-0000-00000000a1aa', 99) $$),
  '23514|%initial_version_is_one%',
  'An initial (root, no predecessor) profile with version != 1 is rejected by project_scientific_profiles_initial_version_is_one'
);

-- ===== 4. Append-only =====

select is(
  exec_affected_rows($$update project_scientific_profiles set project_type = 'HACKED' where id = '30000000-0000-0000-0000-00000000a1aa'$$),
  0, 'No one can update a project_scientific_profiles row (0 rows affected, no UPDATE policy)'
);

select is(
  exec_affected_rows($$delete from project_scientific_profiles where id = '30000000-0000-0000-0000-00000000a1aa'$$),
  0, 'No one can delete a project_scientific_profiles row (0 rows affected, no DELETE policy)'
);

select is(
  (select project_type from project_scientific_profiles where id = '30000000-0000-0000-0000-00000000a1aa'),
  'gold exploration', 'The row is unchanged after the blocked UPDATE attempt'
);

select is(
  (select count(*) from project_scientific_profiles where id = '30000000-0000-0000-0000-00000000a1aa'),
  1::bigint, 'The row still exists after the blocked DELETE attempt'
);

-- ===== 5. RLS / tenant isolation =====

select is(
  (select count(*) from project_scientific_profiles where project_id = '20000000-0000-0000-0000-00000000a1aa'),
  2::bigint, 'Project member (editor) can see both profiles in their own project'
);

select test_as('00000000-0000-0000-0000-000000000a03'); -- viewer, same project

select is(
  (select count(*) from project_scientific_profiles where project_id = '20000000-0000-0000-0000-00000000a1aa'),
  2::bigint, 'Project viewer can read profiles in their own project'
);

select like(
  err_of($$ insert into project_scientific_profiles (project_id, version, project_type)
     values ('20000000-0000-0000-0000-00000000a1aa', 1, 'viewer attempt') $$),
  '42501|%row-level security%',
  'Viewer cannot create a scientific profile (rejected by RLS, not by a privilege/typo error)'
);

select test_as('00000000-0000-0000-0000-000000000b01'); -- Tenant B owner

select is(
  (select count(*) from project_scientific_profiles where project_id = '20000000-0000-0000-0000-00000000a1aa'),
  0::bigint, 'Tenant B owner cannot see Tenant A-SP1 profiles (org isolation)'
);

select like(
  err_of($$ insert into project_scientific_profiles (project_id, version, project_type)
     values ('20000000-0000-0000-0000-00000000a1aa', 1, 'cross-org attempt') $$),
  '42501|%row-level security%',
  'Tenant B owner cannot create a profile in Tenant A-SP1''s project (rejected by RLS)'
);

-- ===== 6/7. Inventory view: schema shape, ACTUAL COUNT CORRECTNESS, no
-- cross-project leakage, security_invoker =====

select test_as('00000000-0000-0000-0000-000000000a02'); -- editor, back in Project SP1-A

select columns_are('public', 'project_data_inventory', ARRAY[
  'project_id', 'document_count', 'dataset_count', 'sample_count', 'assay_result_count',
  'coordinate_count', 'spatialized_coordinate_count', 'drillhole_count', 'drillhole_interval_count',
  'spatial_object_count', 'evidence_count', 'evidence_conflict_count', 'memory_entry_count',
  'uncertainty_assessment_count'
], 'project_data_inventory exposes exactly the expected count columns, nothing extra');

select is(
  (select count(*) from project_data_inventory where project_id = '20000000-0000-0000-0000-00000000b1bb'),
  0::bigint, 'Editor of project A (not a member of B) cannot see project B''s inventory row'
);

-- Gap fixed (Task 3): the original suite only checked column SHAPE and
-- privacy, never that a count reflects real data. Insert one dataset and
-- confirm dataset_count actually becomes 1, not just defaults to 0.
select is(
  (select dataset_count from project_data_inventory where project_id = '20000000-0000-0000-0000-00000000a1aa'),
  0, 'dataset_count is 0 before any dataset exists (sanity baseline)'
);

select lives_ok(
  $$ insert into datasets (id, project_id, name, format, storage_path, dataset_type)
     values ('40000000-0000-0000-0000-00000000a1aa', '20000000-0000-0000-0000-00000000a1aa', 'seed.csv', 'csv',
             'organizations/10000000-0000-0000-0000-00000000a1aa/projects/20000000-0000-0000-0000-00000000a1aa/datasets/seed.csv',
             'csv') $$,
  'Editor can insert a dataset to test inventory count correctness'
);

select is(
  (select dataset_count from project_data_inventory where project_id = '20000000-0000-0000-0000-00000000a1aa'),
  1, 'dataset_count correctly reflects the real dataset that now exists (not just schema-shape correct)'
);

select test_as('00000000-0000-0000-0000-000000000b01'); -- Tenant B owner, back for the leakage check

select is(
  (select count(*) from project_data_inventory where project_id = '20000000-0000-0000-0000-00000000a1aa'),
  0::bigint, 'Tenant B owner cannot see Tenant A-SP1''s row through project_data_inventory (security_invoker RLS)'
);

-- Counts are strictly per-project: project A now has a dataset, yet the
-- Tenant B owner's OWN row must still report 0 (no cross-project counting).
select is(
  (select dataset_count from project_data_inventory where project_id = '20000000-0000-0000-0000-00000000b1bb'),
  0, 'Tenant B owner sees their own project row, and its dataset_count is not polluted by project A''s dataset'
);

select ok(
  (select bool_or(reloptions::text like '%security_invoker=true%') from pg_class where relname = 'project_data_inventory'),
  'project_data_inventory view has security_invoker=true set'
);

select * from finish();
rollback;
