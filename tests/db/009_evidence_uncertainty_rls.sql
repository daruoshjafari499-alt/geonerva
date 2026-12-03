-- tests/db/009_evidence_uncertainty_rls.sql
-- pgTAP suite for Sprint 3 / Part 3 (0011_evidence_uncertainty.sql):
-- evidence / evidence_provenance_links / evidence_conflicts /
-- uncertainty_assessments RLS, append-only immutability, linear-lineage
-- versioning (reused pattern from 0010 Phase A), exactly-one-target/subject
-- CHECK constraints, and cross-project integrity guards. Also covers the
-- memory_provenance_links.evidence_id target added by this migration.
--
-- STATUS: prepared, NOT YET EXECUTED. Migration 0011 has not been applied
-- to the real Geonerva Supabase project (neither has 0010) -- per the
-- standing "stop before touching real Supabase" rule, this file is
-- code-complete and will be run for real (results reported here) only
-- after the user explicitly approves applying 0010 and 0011. See
-- tests/db/README.md.
--
-- Lesson applied from ADR-0008 without needing a live run to rediscover
-- it: an RLS-blocked UPDATE/DELETE affects 0 rows silently, it does not
-- raise -- so "no one can update/delete" tests below use exec_affected_rows,
-- not throws_ok.

begin;
select plan(26);

create extension if not exists pgtap;

insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-0000000008a1', 'owner-a9@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000008a2', 'editor-a9@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000008a3', 'viewer-a9@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000008b1', 'owner-b9@tenant-b.test');

insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000008aa', 'Tenant A9 Org', '00000000-0000-0000-0000-0000000008a1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000008aa', '00000000-0000-0000-0000-0000000008a1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000008aa', '10000000-0000-0000-0000-0000000008aa', 'Project A9', '00000000-0000-0000-0000-0000000008a1');
insert into project_members (project_id, user_id, role) values
  ('20000000-0000-0000-0000-0000000008aa', '00000000-0000-0000-0000-0000000008a1', 'owner'),
  ('20000000-0000-0000-0000-0000000008aa', '00000000-0000-0000-0000-0000000008a2', 'editor'),
  ('20000000-0000-0000-0000-0000000008aa', '00000000-0000-0000-0000-0000000008a3', 'viewer');
insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000008bb', 'Tenant B9 Org', '00000000-0000-0000-0000-0000000008b1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000008bb', '00000000-0000-0000-0000-0000000008b1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000008bb', '10000000-0000-0000-0000-0000000008bb', 'Project B9', '00000000-0000-0000-0000-0000000008b1');

insert into datasets (id, project_id, name, format, storage_path, dataset_type)
values ('50000000-0000-0000-0000-0000000008aa', '20000000-0000-0000-0000-0000000008aa', 'seed.csv', 'csv',
        'organizations/10000000-0000-0000-0000-0000000008aa/projects/20000000-0000-0000-0000-0000000008aa/datasets/seed.csv', 'csv');
insert into datasets (id, project_id, name, format, storage_path, dataset_type)
values ('50000000-0000-0000-0000-0000000008bb', '20000000-0000-0000-0000-0000000008bb', 'seedb.csv', 'csv',
        'organizations/10000000-0000-0000-0000-0000000008bb/projects/20000000-0000-0000-0000-0000000008bb/datasets/seedb.csv', 'csv');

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

select test_as('00000000-0000-0000-0000-0000000008a2'); -- editor

-- 1. Editor can create evidence
select lives_ok(
  $$ insert into evidence (id, project_id, evidence_type, statement, strength, strength_reason)
     values ('e0000000-0000-0000-0000-0000000008aa', '20000000-0000-0000-0000-0000000008aa',
             'laboratory_result', 'Au = 1.2 ppm in sample S1', 'strong', 'Certified lab report, duplicate-checked') $$,
  'Editor can create an evidence row'
);

-- 2. Editor can link evidence to a pipeline record (exactly one target)
select lives_ok(
  $$ insert into evidence_provenance_links (evidence_id, project_id, dataset_id)
     values ('e0000000-0000-0000-0000-0000000008aa', '20000000-0000-0000-0000-0000000008aa',
             '50000000-0000-0000-0000-0000000008aa') $$,
  'Editor can link evidence to a pipeline record'
);

-- 3. evidence_provenance_links: zero targets rejected
select throws_ok(
  $$ insert into evidence_provenance_links (evidence_id, project_id)
     values ('e0000000-0000-0000-0000-0000000008aa', '20000000-0000-0000-0000-0000000008aa') $$,
  null, null,
  'An evidence_provenance_links row with zero targets is rejected'
);

-- 4. evidence_provenance_links: two targets rejected
select throws_ok(
  $$ insert into evidence_provenance_links (evidence_id, project_id, dataset_id, document_id)
     values ('e0000000-0000-0000-0000-0000000008aa', '20000000-0000-0000-0000-0000000008aa',
             '50000000-0000-0000-0000-0000000008aa', '00000000-0000-0000-0000-000000000000') $$,
  null, null,
  'An evidence_provenance_links row with two targets is rejected'
);

-- 5. Cross-project evidence provenance link rejected
select throws_ok(
  $$ insert into evidence_provenance_links (evidence_id, project_id, dataset_id)
     values ('e0000000-0000-0000-0000-0000000008aa', '20000000-0000-0000-0000-0000000008aa',
             '50000000-0000-0000-0000-0000000008bb') $$,
  null, null,
  'Evidence provenance link citing another project''s dataset is rejected'
);

-- 6. Linear lineage: correct supersession succeeds
select lives_ok(
  $$ insert into evidence (id, project_id, evidence_type, statement, strength, strength_reason, supersedes_evidence_id, version)
     values ('e0000000-0000-0000-0000-0000000008ab', '20000000-0000-0000-0000-0000000008aa',
             'laboratory_result', 'Au = 1.25 ppm in sample S1 (re-assayed)', 'strong', 'Repeat assay confirms prior result',
             'e0000000-0000-0000-0000-0000000008aa', 2) $$,
  'Editor can supersede an evidence row with the correct next version'
);

-- 7. Linear lineage: duplicate successor rejected
select throws_ok(
  $$ insert into evidence (project_id, evidence_type, statement, strength, strength_reason, supersedes_evidence_id, version)
     values ('20000000-0000-0000-0000-0000000008aa', 'laboratory_result', 'Second branch attempt', 'weak', 'x',
             'e0000000-0000-0000-0000-0000000008aa', 2) $$,
  null, null,
  'A second evidence row cannot supersede the same predecessor (evidence_one_successor UNIQUE)'
);

-- 8. Self-supersede rejected
select throws_ok(
  $$ insert into evidence (id, project_id, evidence_type, statement, strength, strength_reason, supersedes_evidence_id, version)
     values ('e0000000-0000-0000-0000-0000000008ac', '20000000-0000-0000-0000-0000000008aa',
             'laboratory_result', 'Self ref', 'weak', 'x', 'e0000000-0000-0000-0000-0000000008ac', 1) $$,
  null, null,
  'An evidence row cannot supersede itself (evidence_no_self_supersede CHECK)'
);

-- 9. Original evidence row is untouched after being superseded
select is(
  (select statement from evidence where id = 'e0000000-0000-0000-0000-0000000008aa'),
  'Au = 1.2 ppm in sample S1',
  'The original superseded evidence row is unchanged (immutable)'
);

-- 10. A memory entry (derived_fact) can link to Evidence via
-- memory_provenance_links.evidence_id (the target this migration added)
select lives_ok(
  $$ insert into project_memory_entries (id, project_id, entry_type, title)
     values ('c0000000-0000-0000-0000-0000000008aa', '20000000-0000-0000-0000-0000000008aa', 'derived_fact',
             'Gold grade at S1 exceeds background');
     insert into memory_provenance_links (project_memory_entry_id, project_id, evidence_id)
     values ('c0000000-0000-0000-0000-0000000008aa', '20000000-0000-0000-0000-0000000008aa',
             'e0000000-0000-0000-0000-0000000008ab');
     set constraints all immediate; $$,
  'A derived_fact memory entry can be evidenced by an Evidence row (memory_provenance_links.evidence_id)'
);

-- 11. Conflicting evidence: both preserved, conflict explicitly recorded
select lives_ok(
  $$ insert into evidence (id, project_id, evidence_type, statement, strength, strength_reason)
     values ('e0000000-0000-0000-0000-0000000008ad', '20000000-0000-0000-0000-0000000008aa',
             'laboratory_result', 'Au = 0.4 ppm in sample S1 (second lab)', 'moderate', 'Independent lab, different method') $$,
  'A conflicting second evidence row for the same sample can also be created (not silently dropped)'
);

select lives_ok(
  $$ insert into evidence_conflicts (project_id, evidence_id_a, evidence_id_b, note)
     values ('20000000-0000-0000-0000-0000000008aa', 'e0000000-0000-0000-0000-0000000008ab',
             'e0000000-0000-0000-0000-0000000008ad', 'Two labs disagree on Au grade for S1 -- unresolved') $$,
  'The conflict between the two evidence rows can be explicitly recorded'
);

select throws_ok(
  $$ insert into evidence_conflicts (project_id, evidence_id_a, evidence_id_b)
     values ('20000000-0000-0000-0000-0000000008aa', 'e0000000-0000-0000-0000-0000000008ab',
             'e0000000-0000-0000-0000-0000000008ab') $$,
  null, null,
  'An evidence row cannot be recorded as conflicting with itself'
);

select is(
  (select count(*) from evidence where project_id = '20000000-0000-0000-0000-0000000008aa' and statement like 'Au =%S1%'),
  3::bigint,
  'All three evidence rows about sample S1 still exist -- conflict recording never deletes evidence'
);

-- 12. Uncertainty: exactly-one-subject enforced
select lives_ok(
  $$ insert into uncertainty_assessments (project_id, evidence_id, state, source, explanation)
     values ('20000000-0000-0000-0000-0000000008aa', 'e0000000-0000-0000-0000-0000000008ad',
             'conflicting', 'conflicting_data', 'Two independent lab assays disagree by a factor of 3') $$,
  'Editor can record an uncertainty assessment for a single subject'
);

select throws_ok(
  $$ insert into uncertainty_assessments (project_id, evidence_id, project_memory_entry_id, state, explanation)
     values ('20000000-0000-0000-0000-0000000008aa', 'e0000000-0000-0000-0000-0000000008aa',
             'c0000000-0000-0000-0000-0000000008aa', 'known', 'both subjects set') $$,
  null, null,
  'An uncertainty assessment cannot reference two subjects at once'
);

-- 13. Uncertainty: source required unless state='known'
select throws_ok(
  $$ insert into uncertainty_assessments (project_id, evidence_id, state, explanation)
     values ('20000000-0000-0000-0000-0000000008aa', 'e0000000-0000-0000-0000-0000000008aa',
             'uncertain', 'no source given') $$,
  null, null,
  'An uncertainty assessment with a non-known state requires a source'
);

select lives_ok(
  $$ insert into uncertainty_assessments (project_id, evidence_id, state, explanation)
     values ('20000000-0000-0000-0000-0000000008aa', 'e0000000-0000-0000-0000-0000000008aa', 'known', 'well established') $$,
  'A known-state uncertainty assessment needs no source'
);

-- 14. Viewer: read-only across all new tables
select test_as('00000000-0000-0000-0000-0000000008a3'); -- viewer

select is(
  (select count(*) from evidence where project_id = '20000000-0000-0000-0000-0000000008aa'),
  3::bigint,
  'Viewer can read evidence'
);

select throws_ok(
  $$ insert into evidence (project_id, evidence_type, statement, strength, strength_reason)
     values ('20000000-0000-0000-0000-0000000008aa', 'human_verified', 'Viewer attempt', 'weak', 'x') $$,
  null, null,
  'Viewer cannot create evidence'
);

-- 15. Nobody can UPDATE or DELETE evidence (fully immutable)
select test_as('00000000-0000-0000-0000-0000000008a2'); -- editor

select is(
  exec_affected_rows($$update evidence set statement = 'HACKED' where id = 'e0000000-0000-0000-0000-0000000008aa'$$),
  0,
  'No one can update an evidence row (0 rows affected, no UPDATE policy)'
);

select is(
  exec_affected_rows($$delete from evidence where id = 'e0000000-0000-0000-0000-0000000008aa'$$),
  0,
  'No one can delete an evidence row (0 rows affected, no DELETE policy)'
);

-- 16. Cross-org isolation
select test_as('00000000-0000-0000-0000-0000000008b1'); -- Tenant B owner

select is(
  (select count(*) from evidence where project_id = '20000000-0000-0000-0000-0000000008aa'),
  0::bigint,
  'Tenant B owner cannot see Tenant A9 evidence'
);

select is(
  (select count(*) from evidence_conflicts where project_id = '20000000-0000-0000-0000-0000000008aa'),
  0::bigint,
  'Tenant B owner cannot see Tenant A9 evidence_conflicts'
);

select is(
  (select count(*) from uncertainty_assessments where project_id = '20000000-0000-0000-0000-0000000008aa'),
  0::bigint,
  'Tenant B owner cannot see Tenant A9 uncertainty_assessments'
);

select throws_ok(
  $$ insert into evidence (project_id, evidence_type, statement, strength, strength_reason)
     values ('20000000-0000-0000-0000-0000000008aa', 'human_verified', 'Cross-org attempt', 'weak', 'x') $$,
  null, null,
  'Tenant B owner cannot create evidence in Tenant A9''s project'
);

select * from finish();
rollback;
