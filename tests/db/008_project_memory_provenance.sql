-- tests/db/008_project_memory_provenance.sql
-- pgTAP suite for Sprint 3 / Part 2 (0010_project_memory_and_provenance.sql):
-- project_memory_entries + memory_provenance_links RLS, append-only
-- immutability, versioning/supersession rules, derived_fact evidence
-- requirement (deferred constraint), exactly-one-provenance-target CHECK,
-- and cross-project integrity guards.
--
-- Migration 0010 has not been applied to the real Geonerva Supabase
-- project -- per the standing "stop before touching real Supabase" rule,
-- this file is code-complete and will be run for real (results reported
-- here) only after the user explicitly approves applying 0010 (which now
-- includes the Phase A hardening folded in directly -- see ADR-0018).
-- See tests/db/README.md.

begin;
select plan(18);

create extension if not exists pgtap;

insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-0000000007a1', 'owner-a8@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000007a2', 'editor-a8@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000007a3', 'viewer-a8@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000007b1', 'owner-b8@tenant-b.test');

insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000007aa', 'Tenant A8 Org', '00000000-0000-0000-0000-0000000007a1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000007aa', '00000000-0000-0000-0000-0000000007a1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000007aa', '10000000-0000-0000-0000-0000000007aa', 'Project A8', '00000000-0000-0000-0000-0000000007a1');
insert into project_members (project_id, user_id, role) values
  ('20000000-0000-0000-0000-0000000007aa', '00000000-0000-0000-0000-0000000007a1', 'owner'),
  ('20000000-0000-0000-0000-0000000007aa', '00000000-0000-0000-0000-0000000007a2', 'editor'),
  ('20000000-0000-0000-0000-0000000007aa', '00000000-0000-0000-0000-0000000007a3', 'viewer');
insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000007bb', 'Tenant B8 Org', '00000000-0000-0000-0000-0000000007b1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000007bb', '00000000-0000-0000-0000-0000000007b1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000007bb', '10000000-0000-0000-0000-0000000007bb', 'Project B8', '00000000-0000-0000-0000-0000000007b1');

insert into datasets (id, project_id, name, format, storage_path, dataset_type)
values ('50000000-0000-0000-0000-0000000007aa', '20000000-0000-0000-0000-0000000007aa', 'seed.csv', 'csv',
        'organizations/10000000-0000-0000-0000-0000000007aa/projects/20000000-0000-0000-0000-0000000007aa/datasets/seed.csv', 'csv');
insert into datasets (id, project_id, name, format, storage_path, dataset_type)
values ('50000000-0000-0000-0000-0000000007bb', '20000000-0000-0000-0000-0000000007bb', 'seedb.csv', 'csv',
        'organizations/10000000-0000-0000-0000-0000000007bb/projects/20000000-0000-0000-0000-0000000007bb/datasets/seedb.csv', 'csv');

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

select test_as('00000000-0000-0000-0000-0000000007a2'); -- editor

-- 1. Editor can create a simple project_note (no evidence required)
select lives_ok(
  $$ insert into project_memory_entries (id, project_id, entry_type, title)
     values ('c0000000-0000-0000-0000-0000000007aa', '20000000-0000-0000-0000-0000000007aa', 'project_note', 'Kickoff note') $$,
  'Editor can create a project_note memory entry with no provenance link'
);

-- 2 & 3. derived_fact WITHOUT a link fails at COMMIT (deferred constraint) --
-- tested via a nested subtransaction so the outer test transaction survives.
select throws_ok(
  $$ insert into project_memory_entries (id, project_id, entry_type, title)
     values ('c0000000-0000-0000-0000-0000000007ab', '20000000-0000-0000-0000-0000000007aa', 'derived_fact', 'Orphan fact');
     set constraints all immediate; $$,
  null, null,
  'A derived_fact entry with zero provenance links is rejected (evidence required)'
);

-- 4. derived_fact WITH a link succeeds
select lives_ok(
  $$ insert into project_memory_entries (id, project_id, entry_type, title)
     values ('c0000000-0000-0000-0000-0000000007ac', '20000000-0000-0000-0000-0000000007aa', 'derived_fact', 'Evidenced fact');
     insert into memory_provenance_links (project_memory_entry_id, project_id, dataset_id)
     values ('c0000000-0000-0000-0000-0000000007ac', '20000000-0000-0000-0000-0000000007aa', '50000000-0000-0000-0000-0000000007aa');
     set constraints all immediate; $$,
  'A derived_fact entry WITH a provenance link is accepted'
);

-- 5. Provenance link exactly-one-target CHECK: zero targets rejected
select throws_ok(
  $$ insert into memory_provenance_links (project_memory_entry_id, project_id)
     values ('c0000000-0000-0000-0000-0000000007aa', '20000000-0000-0000-0000-0000000007aa') $$,
  null, null,
  'A provenance link with zero targets is rejected by the CHECK constraint'
);

-- 6. Provenance link exactly-one-target CHECK: two targets rejected
select throws_ok(
  $$ insert into memory_provenance_links (project_memory_entry_id, project_id, dataset_id, document_id)
     values ('c0000000-0000-0000-0000-0000000007aa', '20000000-0000-0000-0000-0000000007aa',
             '50000000-0000-0000-0000-0000000007aa', '00000000-0000-0000-0000-000000000000') $$,
  null, null,
  'A provenance link with two targets is rejected by the CHECK constraint'
);

-- 7. Cross-project provenance link rejected: Project A entry citing Project B's dataset
select throws_ok(
  $$ insert into memory_provenance_links (project_memory_entry_id, project_id, dataset_id)
     values ('c0000000-0000-0000-0000-0000000007aa', '20000000-0000-0000-0000-0000000007aa',
             '50000000-0000-0000-0000-0000000007bb') $$,
  null, null,
  'A provenance link citing another project''s dataset is rejected'
);

-- 8. Versioning: correct supersession succeeds
select lives_ok(
  $$ insert into project_memory_entries (id, project_id, entry_type, title, supersedes_entry_id, version)
     values ('c0000000-0000-0000-0000-0000000007ad', '20000000-0000-0000-0000-0000000007aa', 'project_note',
             'Corrected kickoff note', 'c0000000-0000-0000-0000-0000000007aa', 2) $$,
  'Editor can supersede a memory entry with the correct next version number'
);

-- 9. Versioning: wrong version number rejected
select throws_ok(
  $$ insert into project_memory_entries (project_id, entry_type, title, supersedes_entry_id, version)
     values ('20000000-0000-0000-0000-0000000007aa', 'project_note', 'Bad version',
             'c0000000-0000-0000-0000-0000000007ad', 99) $$,
  null, null,
  'Superseding with an incorrect version number is rejected'
);

-- 9b. Phase A hardening: self-supersede rejected (id = supersedes_entry_id)
select throws_ok(
  $$ insert into project_memory_entries (id, project_id, entry_type, title, supersedes_entry_id, version)
     values ('c0000000-0000-0000-0000-0000000007ae', '20000000-0000-0000-0000-0000000007aa', 'project_note',
             'Self-reference attempt', 'c0000000-0000-0000-0000-0000000007ae', 1) $$,
  null, null,
  'An entry cannot supersede itself (project_memory_no_self_supersede CHECK)'
);

-- 9c. Phase A hardening: duplicate successor rejected -- c0000000...aa
-- (version 1) already has a successor (...ad, version 2, inserted in test
-- 8); a second entry also claiming to supersede ...aa must fail.
select throws_ok(
  $$ insert into project_memory_entries (project_id, entry_type, title, supersedes_entry_id, version)
     values ('20000000-0000-0000-0000-0000000007aa', 'project_note', 'Second branch attempt',
             'c0000000-0000-0000-0000-0000000007aa', 2) $$,
  null, null,
  'A second entry cannot supersede the same predecessor -- lineage must stay linear (project_memory_one_successor UNIQUE)'
);

-- 10. Original entry (e1) is untouched after being superseded
select is(
  (select title from project_memory_entries where id = 'c0000000-0000-0000-0000-0000000007aa'),
  'Kickoff note',
  'The original superseded entry is unchanged (immutable)'
);

-- 11. Viewer: read-only
select test_as('00000000-0000-0000-0000-0000000007a3');

select is(
  (select count(*) from project_memory_entries where project_id = '20000000-0000-0000-0000-0000000007aa'),
  3::bigint,
  'Viewer can read project memory entries'
);

select throws_ok(
  $$ insert into project_memory_entries (project_id, entry_type, title)
     values ('20000000-0000-0000-0000-0000000007aa', 'project_note', 'Viewer note') $$,
  null, null,
  'Viewer cannot create a memory entry'
);

-- 12 & 13. Nobody can UPDATE or DELETE a memory entry (fully immutable)
select test_as('00000000-0000-0000-0000-0000000007a2'); -- editor

select is(
  exec_affected_rows($$update project_memory_entries set title = 'HACKED' where id = 'c0000000-0000-0000-0000-0000000007aa'$$),
  0,
  'No one can update a project_memory_entries row (0 rows affected, no UPDATE policy)'
);

select is(
  exec_affected_rows($$delete from project_memory_entries where id = 'c0000000-0000-0000-0000-0000000007aa'$$),
  0,
  'No one can delete a project_memory_entries row (0 rows affected, no DELETE policy)'
);

-- 14. Cross-org isolation
select test_as('00000000-0000-0000-0000-0000000007b1'); -- Tenant B owner

select is(
  (select count(*) from project_memory_entries where project_id = '20000000-0000-0000-0000-0000000007aa'),
  0::bigint,
  'Tenant B owner cannot see Tenant A8 memory entries'
);

select is(
  (select count(*) from memory_provenance_links where project_id = '20000000-0000-0000-0000-0000000007aa'),
  0::bigint,
  'Tenant B owner cannot see Tenant A8 provenance links'
);

select throws_ok(
  $$ insert into project_memory_entries (project_id, entry_type, title)
     values ('20000000-0000-0000-0000-0000000007aa', 'project_note', 'Cross-org attempt') $$,
  null, null,
  'Tenant B owner cannot create a memory entry in Tenant A8''s project'
);

select * from finish();
rollback;
