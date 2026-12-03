-- tests/db/012_target_intelligence.sql
-- pgTAP suite for Sprint 4 / Part 2 DRAFT (0014_target_intelligence_foundation.sql).
--
-- STATUS: WRITTEN, NOT RUN. Migration 0014 (and 0013 before it) has not been
-- applied to any database, so none of these assertions has ever executed.
-- Expected error codes/messages below come from reading the migration, not
-- from observed runs. Run it only on a NON-production Supabase-compatible
-- database after 0001-0014 are applied (docs/runbooks/nonprod-db-validation.md).
--
-- Rejections are asserted with err_of(): it returns 'SQLSTATE|message', so a
-- typo'd column, a missing table or a privilege error CANNOT pass for the
-- wrong reason. The whole file runs in BEGIN/ROLLBACK (no fixture survives).

begin;
select plan(64);

create extension if not exists pgtap;

-- ===== Fixtures (created as superuser, before any role switch) =====
insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-00000000c001', 'owner-ti@tenant-a.test'),
  ('00000000-0000-0000-0000-00000000c002', 'editor-ti@tenant-a.test'),
  ('00000000-0000-0000-0000-00000000c003', 'viewer-ti@tenant-a.test'),
  ('00000000-0000-0000-0000-00000000c004', 'editor-both-ti@tenant-a.test'),
  ('00000000-0000-0000-0000-00000000c0b1', 'owner-ti@tenant-b.test');

insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-00000000a0a0', 'Tenant A-TI Org', '00000000-0000-0000-0000-00000000c001'),
  ('10000000-0000-0000-0000-00000000b0b0', 'Tenant B-TI Org', '00000000-0000-0000-0000-00000000c0b1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-00000000a0a0', '00000000-0000-0000-0000-00000000c001', 'owner'),
  ('10000000-0000-0000-0000-00000000b0b0', '00000000-0000-0000-0000-00000000c0b1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-00000000a0a0', '10000000-0000-0000-0000-00000000a0a0', 'Project TI-A', '00000000-0000-0000-0000-00000000c001'),
  ('20000000-0000-0000-0000-00000000b0b0', '10000000-0000-0000-0000-00000000b0b0', 'Project TI-B', '00000000-0000-0000-0000-00000000c0b1');
insert into project_members (project_id, user_id, role) values
  ('20000000-0000-0000-0000-00000000a0a0', '00000000-0000-0000-0000-00000000c001', 'owner'),
  ('20000000-0000-0000-0000-00000000a0a0', '00000000-0000-0000-0000-00000000c002', 'editor'),
  ('20000000-0000-0000-0000-00000000a0a0', '00000000-0000-0000-0000-00000000c003', 'viewer'),
  -- c004 is an editor in BOTH projects: RLS passes in project B, so only the
  -- triggers can reject the cross-project statements below.
  ('20000000-0000-0000-0000-00000000a0a0', '00000000-0000-0000-0000-00000000c004', 'editor'),
  ('20000000-0000-0000-0000-00000000b0b0', '00000000-0000-0000-0000-00000000c004', 'editor'),
  ('20000000-0000-0000-0000-00000000b0b0', '00000000-0000-0000-0000-00000000c0b1', 'owner');

insert into evidence (id, project_id, evidence_type, statement, strength, strength_reason) values
  ('e0000000-0000-0000-0000-00000000ea01', '20000000-0000-0000-0000-00000000a0a0', 'laboratory_result', 'Au anomaly in stream sediment', 'moderate', 'lab report'),
  ('e0000000-0000-0000-0000-00000000ea02', '20000000-0000-0000-0000-00000000a0a0', 'geological_observation', 'Silicified breccia in outcrop', 'weak', 'single field note'),
  ('e0000000-0000-0000-0000-00000000eb01', '20000000-0000-0000-0000-00000000b0b0', 'laboratory_result', 'Cu value in project B', 'moderate', 'lab report');

insert into canonical_spatial_objects (id, project_id, object_type, name, human_reason) values
  ('50000000-0000-0000-0000-0000000050a1', '20000000-0000-0000-0000-00000000a0a0', 'target_area', 'TA polygon A', 'drawn from field notes'),
  ('50000000-0000-0000-0000-0000000050a2', '20000000-0000-0000-0000-00000000a0a0', 'exploration_area', 'Block A (wrong type for a target)', 'drawn from field notes'),
  ('50000000-0000-0000-0000-0000000050b1', '20000000-0000-0000-0000-00000000b0b0', 'target_area', 'TA polygon B', 'drawn from field notes');

-- T_A2: a second target in project A (cross-target supersede test); T_A3: a
-- target with NO lifecycle event and NO version (first-event test).
insert into exploration_targets (id, project_id, target_level, origin_type) values
  ('30000000-0000-0000-0000-0000000030a2', '20000000-0000-0000-0000-00000000a0a0', 'target', 'human_defined'),
  ('30000000-0000-0000-0000-0000000030a3', '20000000-0000-0000-0000-00000000a0a0', 'zone', 'imported');
insert into exploration_target_versions (id, project_id, target_id, version, name) values
  ('40000000-0000-0000-0000-0000000040b1', '20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a2', 1, 'Second target');
insert into target_lifecycle_events (project_id, target_id, seq, from_state, to_state, reason) values
  ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a2', 1, null, 'candidate', 'fixture');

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

create or replace function err_of(p_sql text) returns text as $$
begin
  execute p_sql;
  return 'no_error|';
exception when others then
  return sqlstate || '|' || sqlerrm;
end;
$$ language plpgsql;

-- ===== 0. Structure (superuser) =====
select has_table('public', 'exploration_targets', 'exploration_targets exists');
select has_table('public', 'exploration_target_versions', 'exploration_target_versions exists');
select has_table('public', 'target_lifecycle_events', 'target_lifecycle_events exists');
select has_table('public', 'target_evidence_links', 'target_evidence_links exists');
select has_view('public', 'target_current_state', 'target_current_state view exists');
select has_view('public', 'target_evidence_current_links', 'target_evidence_current_links view exists');
select has_function('public'::name, 'create_exploration_target'::name, 'create_exploration_target() exists');
select ok(
  (select count(*) from pg_class where relname in ('target_current_state', 'target_evidence_current_links') and reloptions::text like '%security_invoker=true%') = 2,
  'both target views have security_invoker=true'
);
select is(
  (select count(*) from pg_policies where tablename in ('exploration_targets', 'exploration_target_versions', 'target_lifecycle_events', 'target_evidence_links') and cmd in ('UPDATE', 'DELETE', 'ALL')),
  0::bigint, 'no UPDATE/DELETE/ALL policy exists on any target table (append-only)'
);
select is(
  (select count(*) from pg_class where relname in ('exploration_targets', 'exploration_target_versions', 'target_lifecycle_events', 'target_evidence_links') and relrowsecurity),
  4::bigint, 'RLS is enabled on all four target tables'
);

-- ===== 1. Creation as an editor of project A =====
select test_as('00000000-0000-0000-0000-00000000c002');

select lives_ok(
  $$ insert into exploration_targets (id, project_id, target_level, origin_type)
     values ('30000000-0000-0000-0000-0000000030a1', '20000000-0000-0000-0000-00000000a0a0', 'target', 'human_defined') $$,
  'Editor can create a target identity'
);
select lives_ok(
  $$ insert into exploration_target_versions (id, project_id, target_id, version, name, target_type, geological_context)
     values ('40000000-0000-0000-0000-0000000040a1', '20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 1,
             'Anomaly 1', 'geochemical anomaly', 'quartz veins in andesite') $$,
  'Editor can create version 1 (no geometry yet)'
);
select lives_ok(
  $$ insert into target_lifecycle_events (project_id, target_id, seq, from_state, to_state, reason)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 1, null, 'candidate', 'entered by geologist') $$,
  'Editor can record the first lifecycle event (candidate)'
);
select is(
  (select lifecycle_state from target_current_state where target_id = '30000000-0000-0000-0000-0000000030a1'),
  'candidate', 'target_current_state shows lifecycle_state=candidate'
);
select ok(
  (select spatial_object_id is null from target_current_state where target_id = '30000000-0000-0000-0000-0000000030a1'),
  'a target with no geometry reports spatial_object_id NULL (not defined), not a fabricated value'
);

-- ===== 2. Versioning =====
select lives_ok(
  $$ insert into exploration_target_versions (id, project_id, target_id, version, supersedes_version_id, name, spatial_object_id, positional_uncertainty_m, positional_uncertainty_basis)
     values ('40000000-0000-0000-0000-0000000040a2', '20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 2,
             '40000000-0000-0000-0000-0000000040a1', 'Anomaly 1 (outlined)', '50000000-0000-0000-0000-0000000050a1', 250, '1:100,000 map scale') $$,
  'Version 2 supersedes version 1 and attaches a target_area geometry with stated uncertainty and basis'
);
select is(
  (select version from target_current_state where target_id = '30000000-0000-0000-0000-0000000030a1'),
  2, 'target_current_state now reports version 2'
);
select matches(
  err_of($$ insert into exploration_target_versions (project_id, target_id, version, supersedes_version_id, name)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 2, '40000000-0000-0000-0000-0000000040a1', 'branch attempt') $$),
  '^23505[|].*(one_successor|unique_per_target)',
  'a second successor for the same version is rejected by a UNIQUE constraint (no branching)'
);
select like(
  err_of($$ insert into exploration_target_versions (project_id, target_id, version, supersedes_version_id, name)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 9, '40000000-0000-0000-0000-0000000040a2', 'skipped') $$),
  'P0001|%exactly one greater%',
  'a skipped version number is rejected by the trigger'
);
select like(
  err_of($$ insert into exploration_target_versions (project_id, target_id, version, name)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 99, 'root 99') $$),
  '23514|%initial_version_is_one%',
  'a root version other than 1 is rejected by exploration_target_versions_initial_version_is_one'
);
select matches(
  err_of($$ insert into exploration_target_versions (id, project_id, target_id, version, supersedes_version_id, name)
     values ('40000000-0000-0000-0000-0000000040ff', '20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 2,
             '40000000-0000-0000-0000-0000000040ff', 'self') $$),
  '^(P0001|23514)[|]',
  'self-supersede is rejected (trigger or CHECK)'
);
select like(
  err_of($$ insert into exploration_target_versions (project_id, target_id, version, supersedes_version_id, name)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a2', 2, '40000000-0000-0000-0000-0000000040a1', 'wrong target') $$),
  'P0001|%different target%',
  'superseding a version that belongs to a different target is rejected'
);
-- c004 is an editor in both projects, so RLS cannot be what rejects this.
select test_as('00000000-0000-0000-0000-00000000c004');
select like(
  err_of($$ insert into exploration_target_versions (project_id, target_id, version, supersedes_version_id, name)
     values ('20000000-0000-0000-0000-00000000b0b0', '30000000-0000-0000-0000-0000000030a1', 3, '40000000-0000-0000-0000-0000000040a2', 'wrong project') $$),
  'P0001|%does not match the project of the referenced target%',
  'a version whose project_id differs from its target''s project is rejected by the trigger (not by RLS)'
);
select test_as('00000000-0000-0000-0000-00000000c002');
select like(
  err_of($$ insert into exploration_target_versions (project_id, target_id, version, supersedes_version_id, name, spatial_object_id)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 3, '40000000-0000-0000-0000-0000000040a2', 'foreign geometry',
             '50000000-0000-0000-0000-0000000050b1') $$),
  'P0001|%same project%',
  'a geometry from another project is rejected'
);
select like(
  err_of($$ insert into exploration_target_versions (project_id, target_id, version, supersedes_version_id, name, spatial_object_id)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 3, '40000000-0000-0000-0000-0000000040a2', 'wrong type',
             '50000000-0000-0000-0000-0000000050a2') $$),
  'P0001|%type target_area%',
  'a spatial object that is not of type target_area is rejected'
);
select like(
  err_of($$ insert into exploration_target_versions (project_id, target_id, version, supersedes_version_id, name, positional_uncertainty_m)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 3, '40000000-0000-0000-0000-0000000040a2', 'no basis', 100) $$),
  '23514|%uncertainty_has_basis%',
  'a positional uncertainty without its basis is rejected'
);
select like(
  err_of($$ insert into exploration_target_versions (project_id, target_id, version, supersedes_version_id, name, positional_uncertainty_m, positional_uncertainty_basis)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 3, '40000000-0000-0000-0000-0000000040a2', 'zero', 0, 'GNSS') $$),
  '23514|%uncertainty_positive%',
  'a positional uncertainty of 0 is rejected (unknown is not zero)'
);
select like(
  err_of($$ insert into exploration_target_versions (project_id, target_id, version, supersedes_version_id, name)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 3, '40000000-0000-0000-0000-0000000040a2', '   ') $$),
  '23514|%name_not_blank%',
  'a blank name is rejected'
);

-- ===== 3. Lifecycle =====
select lives_ok(
  $$ insert into target_lifecycle_events (project_id, target_id, seq, from_state, to_state, reason)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 2, 'candidate', 'under_review', 'start review') $$,
  'candidate -> under_review is accepted'
);
select like(
  err_of($$ insert into target_lifecycle_events (project_id, target_id, seq, from_state, to_state, reason)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 3, 'under_review', 'candidate', 'backwards') $$),
  'P0001|%is not allowed%',
  'an illegal transition (under_review -> candidate) is rejected'
);
select like(
  err_of($$ insert into target_lifecycle_events (project_id, target_id, seq, from_state, to_state, reason)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 3, 'candidate', 'deferred', 'stale from_state') $$),
  'P0001|%does not match the current lifecycle state%',
  'a from_state that is not the current state is rejected'
);
select like(
  err_of($$ insert into target_lifecycle_events (project_id, target_id, seq, from_state, to_state, reason)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 5, 'under_review', 'prioritized', 'gap') $$),
  'P0001|%no preceding event%',
  'a gap in the seq chain is rejected'
);
select like(
  err_of($$ insert into target_lifecycle_events (project_id, target_id, seq, from_state, to_state, reason)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 1, null, 'candidate', 'duplicate first event') $$),
  '23505|%unique_seq%',
  'a second event with the same seq is rejected (no forked history)'
);
select like(
  err_of($$ insert into target_lifecycle_events (project_id, target_id, seq, from_state, to_state, reason)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a3', 1, null, 'prioritized', 'skips candidate') $$),
  '23514|%first_event%',
  'the first lifecycle event must be candidate'
);
select like(
  err_of($$ insert into target_lifecycle_events (project_id, target_id, seq, from_state, to_state, reason)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 3, 'under_review', 'prioritized', '   ') $$),
  '23514|%reason_not_blank%',
  'a blank lifecycle reason is rejected'
);
select lives_ok(
  $$ insert into target_lifecycle_events (project_id, target_id, seq, from_state, to_state, reason)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 3, 'under_review', 'prioritized', 'meets field-check criteria') $$,
  'under_review -> prioritized is accepted'
);
select is(
  (select lifecycle_state from target_current_state where target_id = '30000000-0000-0000-0000-0000000030a1'),
  'prioritized', 'target_current_state reports the latest lifecycle state'
);

-- ===== 4. Evidence links (stance lives on the association) =====
select lives_ok(
  $$ insert into target_evidence_links (id, project_id, target_id, evidence_id, evidence_domain, stance, stance_reason)
     values ('70000000-0000-0000-0000-0000000070a1', '20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1',
             'e0000000-0000-0000-0000-00000000ea01', 'geochemistry', 'supports', 'Au anomaly coincides with the outlined area') $$,
  'Editor can link evidence to a target with a stance and a reason'
);
select like(
  err_of($$ insert into target_evidence_links (project_id, target_id, evidence_id, evidence_domain, stance, stance_reason)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 'e0000000-0000-0000-0000-00000000ea01',
             'geochemistry', 'contradicts', 'second root for the same pair') $$),
  '23505|%uq_target_evidence_root_link%',
  'a second ROOT link for the same (target, evidence) pair is rejected'
);
select lives_ok(
  $$ insert into target_evidence_links (id, project_id, target_id, evidence_id, evidence_domain, stance, stance_reason, version, supersedes_link_id)
     values ('70000000-0000-0000-0000-0000000070a2', '20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1',
             'e0000000-0000-0000-0000-00000000ea01', 'geochemistry', 'contradicts', 'reassessed: sampling contamination suspected', 2,
             '70000000-0000-0000-0000-0000000070a1') $$,
  'a stance can be revised by superseding the link (history kept)'
);
select is(
  (select stance from target_evidence_current_links where target_id = '30000000-0000-0000-0000-0000000030a1' and evidence_id = 'e0000000-0000-0000-0000-00000000ea01'),
  'contradicts', 'the current-links view shows the revised stance'
);
select is(
  (select count(*) from target_evidence_links where target_id = '30000000-0000-0000-0000-0000000030a1' and evidence_id = 'e0000000-0000-0000-0000-00000000ea01'),
  2::bigint, 'both the original and the revised link still exist (nothing is overwritten)'
);
select like(
  err_of($$ insert into target_evidence_links (project_id, target_id, evidence_id, evidence_domain, stance, stance_reason)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 'e0000000-0000-0000-0000-00000000eb01',
             'geochemistry', 'supports', 'evidence of another project') $$),
  'P0001|%project of the referenced evidence%',
  'linking evidence of another project is rejected'
);
select like(
  err_of($$ insert into target_evidence_links (project_id, target_id, evidence_id, evidence_domain, stance, stance_reason, version, supersedes_link_id)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 'e0000000-0000-0000-0000-00000000ea02',
             'field_observation', 'supports', 'wrong pair', 2, '70000000-0000-0000-0000-0000000070a1') $$),
  'P0001|%same target and the same evidence%',
  'a superseding link must concern the same target and evidence'
);
select like(
  err_of($$ insert into target_evidence_links (project_id, target_id, evidence_id, evidence_domain, stance, stance_reason)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 'e0000000-0000-0000-0000-00000000ea02',
             'field_observation', 'probably_supports', 'bad stance') $$),
  '23514|%stance%',
  'an unknown stance value is rejected'
);
select like(
  err_of($$ insert into target_evidence_links (project_id, target_id, evidence_id, evidence_domain, stance, stance_reason)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 'e0000000-0000-0000-0000-00000000ea02',
             'field_observation', 'neutral', '   ') $$),
  '23514|%reason_not_blank%',
  'a link without a stated reason is rejected'
);
select like(
  err_of($$ insert into target_evidence_links (project_id, target_id, evidence_id, evidence_domain, stance, stance_reason)
     values ('20000000-0000-0000-0000-00000000a0a0', '30000000-0000-0000-0000-0000000030a1', 'e0000000-0000-0000-0000-00000000ea02',
             'astrology', 'neutral', 'bad domain') $$),
  '23514|%evidence_domain%',
  'an unknown evidence_domain is rejected'
);

-- ===== 5. Atomic creation (RPC) =====
select lives_ok(
  $$ select create_exploration_target('20000000-0000-0000-0000-00000000a0a0'::uuid, 'zone', 'human_defined', 'RPC zone') $$,
  'create_exploration_target() creates a zone in one call'
);
select is(
  (select lifecycle_state from target_current_state where name = 'RPC zone'),
  'candidate', 'the RPC-created target has version 1 and lifecycle state candidate'
);
select like(
  err_of($$ select create_exploration_target('20000000-0000-0000-0000-00000000a0a0'::uuid, 'blob', 'human_defined', 'RPC bad level') $$),
  '23514|%target_level%',
  'the RPC rejects an invalid target_level'
);
select like(
  err_of($$ select create_exploration_target('20000000-0000-0000-0000-00000000a0a0'::uuid, 'target', 'human_defined', 'RPC bad basis',
             null, null, null, null, 10, null, null) $$),
  '23514|%uncertainty_has_basis%',
  'the RPC rejects an uncertainty without a basis (failure happens at the 2nd insert)'
);
select is(
  (select count(*) from exploration_targets where project_id = '20000000-0000-0000-0000-00000000a0a0'),
  4::bigint, 'failed RPC calls left no partial rows (targets in project A: T_A, T_A2, T_A3 and the RPC zone)'
);

-- ===== 6. Append-only =====
select is(
  exec_affected_rows($$update exploration_target_versions set name = 'HACKED' where id = '40000000-0000-0000-0000-0000000040a1'$$),
  0, 'no one can update a target version (0 rows affected, no UPDATE policy)'
);
select is(
  exec_affected_rows($$delete from exploration_targets where id = '30000000-0000-0000-0000-0000000030a1'$$),
  0, 'no one can delete a target (0 rows affected, no DELETE policy)'
);
select is(
  (select name from exploration_target_versions where id = '40000000-0000-0000-0000-0000000040a1'),
  'Anomaly 1', 'the version row is unchanged after the blocked UPDATE'
);

-- ===== 7. Viewer =====
select test_as('00000000-0000-0000-0000-00000000c003');
select is(
  (select count(*) from target_current_state where project_id = '20000000-0000-0000-0000-00000000a0a0'),
  4::bigint, 'a viewer can read every target of their own project through the view'
);
select like(
  err_of($$ insert into exploration_targets (project_id, target_level, origin_type)
     values ('20000000-0000-0000-0000-00000000a0a0', 'target', 'human_defined') $$),
  '42501|%row-level security%',
  'a viewer cannot create a target (RLS)'
);
select like(
  err_of($$ select create_exploration_target('20000000-0000-0000-0000-00000000a0a0'::uuid, 'target', 'human_defined', 'viewer attempt') $$),
  '42501|%row-level security%',
  'a viewer cannot use the RPC either (security invoker: RLS still applies)'
);

-- ===== 8. Tenant isolation (owner of project B) =====
select test_as('00000000-0000-0000-0000-00000000c0b1');
select is(
  (select count(*) from exploration_targets where project_id = '20000000-0000-0000-0000-00000000a0a0'),
  0::bigint, 'B owner cannot see project A targets (base table)'
);
select is(
  (select count(*) from target_current_state where project_id = '20000000-0000-0000-0000-00000000a0a0'),
  0::bigint, 'B owner cannot see project A targets through target_current_state'
);
select is(
  (select count(*) from target_evidence_current_links where project_id = '20000000-0000-0000-0000-00000000a0a0'),
  0::bigint, 'B owner cannot see project A links through target_evidence_current_links'
);
select like(
  err_of($$ insert into exploration_targets (project_id, target_level, origin_type)
     values ('20000000-0000-0000-0000-00000000a0a0', 'target', 'human_defined') $$),
  '42501|%row-level security%',
  'B owner cannot create a target in project A'
);
-- positive control: the views do work for an authorized user in project B.
select lives_ok(
  $$ select create_exploration_target('20000000-0000-0000-0000-00000000b0b0'::uuid, 'target', 'human_defined', 'B target') $$,
  'B owner can create a target in their own project'
);
select is(
  (select count(*) from target_current_state where project_id = '20000000-0000-0000-0000-00000000b0b0'),
  1::bigint, 'B owner sees exactly their own target (and none of project A''s)'
);

select * from finish();
rollback;
