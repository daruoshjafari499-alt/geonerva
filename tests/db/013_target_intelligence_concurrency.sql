-- tests/db/013_target_intelligence_concurrency.sql
-- STATUS: PREPARED, NOT RUN. Requires migrations 0001-0015 on a
-- non-production Supabase-compatible database.
--
-- This suite verifies the atomic append functions structurally and
-- sequentially. True two-session concurrency must additionally be exercised
-- with a PostgreSQL client/pgbench because pgTAP runs in one session.

begin;
select plan(12);
create extension if not exists pgtap;

select has_function('public'::name, 'append_exploration_target_version'::name, 'atomic target version function exists');
select has_function('public'::name, 'append_target_lifecycle_event'::name, 'atomic lifecycle function exists');
select has_function('public'::name, 'append_target_evidence_link'::name, 'atomic evidence link function exists');

select is(
  (select count(*) from pg_proc where proname in (
    'append_exploration_target_version',
    'append_target_lifecycle_event',
    'append_target_evidence_link'
  ) and prosecdef = false),
  3::bigint,
  'atomic append functions are SECURITY INVOKER'
);

select is(
  (select count(*) from pg_proc where proname in (
    'append_exploration_target_version',
    'append_target_lifecycle_event',
    'append_target_evidence_link'
  ) and prosrc like '%for update%'),
  3::bigint,
  'each atomic append function locks the target/head before insert'
);

select is(
  (select count(*) from pg_proc where proname in (
    'append_exploration_target_version',
    'append_target_lifecycle_event',
    'append_target_evidence_link'
  ) and prosrc like '%return to_jsonb%'),
  3::bigint,
  'each atomic append function returns the inserted record'
);

select is(
  (select count(*) from pg_policies where tablename in (
    'exploration_target_versions', 'target_lifecycle_events', 'target_evidence_links'
  ) and cmd in ('UPDATE', 'DELETE', 'ALL')),
  0::bigint,
  'append-only target history has no update/delete policy'
);

select ok(
  exists (select 1 from pg_constraint where conname = 'exploration_target_versions_one_successor'),
  'version history has one-successor constraint'
);
select ok(
  exists (select 1 from pg_constraint where conname = 'exploration_target_versions_unique_per_target'),
  'versions are unique per target'
);
select ok(
  exists (select 1 from pg_constraint where conname = 'target_lifecycle_events_unique_seq'),
  'lifecycle sequence is unique per target'
);
select ok(
  exists (select 1 from pg_index where indexrelid::regclass::text = 'uq_target_evidence_root_link'),
  'evidence has one root chain per target/evidence pair'
);
select ok(
  exists (select 1 from pg_constraint where conname = 'target_evidence_links_one_successor'),
  'evidence history has one-successor constraint'
);

select * from finish();
rollback;
