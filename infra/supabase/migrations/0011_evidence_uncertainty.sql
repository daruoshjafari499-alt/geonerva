-- 0011_evidence_uncertainty.sql
-- Sprint 3 / Part 3 -- Evidence & Uncertainty Layer.
--
-- Reuses (not duplicates): the exact same 14-target typed-FK provenance
-- pattern from memory_provenance_links (0010), the exact same linear-
-- lineage versioning invariants from project_memory_entries (0010, Phase A
-- hardened), and app.* RLS helper functions from Sprint 1. See ADR-0018.
--
-- One addition to 0010's table: memory_provenance_links gets a 15th
-- possible target, evidence_id, so a project_memory_entries row (typically
-- a derived_fact) can point at a piece of Evidence rather than only at a
-- raw pipeline record -- completing the chain the directive asks for:
-- Claim/Memory Entry -> Evidence -> Source/Canonical Record.

-- ===== Extend memory_provenance_links with an evidence_id target =====
-- (0010 has not been applied to a live environment yet either, but this is
-- still written as a proper forward ALTER, not an edit to 0010's own DDL,
-- since 0011 is a genuinely separate migration built on top of it.)

alter table memory_provenance_links add column evidence_id uuid;
-- FK added after the `evidence` table exists, below.

-- ===== Evidence =====
-- Same immutability class as project_memory_entries: no UPDATE policy at
-- all, linear-lineage versioning via supersedes_evidence_id (identical
-- invariants, reusing app/common/versioning.py in application code).

create table evidence (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  evidence_type text not null check (evidence_type in (
    'direct_measurement', 'laboratory_result', 'geological_observation',
    'geophysical_observation', 'remote_sensing_observation', 'historical_record',
    'human_verified', 'derived_from_data', 'external_reference'
  )),
  statement text not null,
  -- Strength is never a bare label -- every strength must carry its reason
  -- (directive B4), enforced as NOT NULL, not just a UI convention.
  strength text not null check (strength in ('strong', 'moderate', 'weak', 'unknown')),
  strength_reason text not null,
  status text not null default 'active' check (status in ('active', 'superseded', 'disputed', 'invalidated')),
  supersedes_evidence_id uuid references evidence(id) on delete restrict,
  version int not null default 1,
  created_by uuid references auth.users(id) default auth.uid(),
  created_at timestamptz not null default now(),
  constraint evidence_version_positive check (version >= 1),
  constraint evidence_no_self_supersede check (supersedes_evidence_id is null or supersedes_evidence_id <> id),
  constraint evidence_one_successor unique (supersedes_evidence_id)
);

create index idx_evidence_project on evidence(project_id);
create index idx_evidence_type on evidence(evidence_type);
create index idx_evidence_status on evidence(status);

alter table memory_provenance_links
  add constraint memory_provenance_links_evidence_id_fkey
  foreign key (evidence_id) references evidence(id) on delete restrict;

-- Re-point the exactly-one-target CHECK to include evidence_id (15 targets
-- now). Dropping and recreating a CHECK that was never live is a normal
-- part of building 0011 on top of 0010, not a rewrite of applied history.

alter table memory_provenance_links drop constraint memory_provenance_exactly_one_target;
alter table memory_provenance_links add constraint memory_provenance_exactly_one_target check (
  num_nonnulls(
    ingestion_event_id, document_id, dataset_id, validation_run_id, validation_result_id,
    schema_mapping_run_id, schema_mapping_result_id, mapping_review_id,
    canonical_materialization_run_id, canonical_sample_id, canonical_drillhole_id,
    canonical_drillhole_interval_id, canonical_coordinate_id, canonical_assay_result_id,
    evidence_id
  ) = 1
);

create index idx_memory_links_evidence on memory_provenance_links(evidence_id) where evidence_id is not null;

-- ===== Evidence Provenance Links =====
-- Structurally identical to memory_provenance_links -- same 14 pipeline-
-- stage targets, same exactly-one CHECK, same source_row_number/
-- source_field_name columns. This is the SAME abstraction pattern
-- deliberately reapplied to a second owner type (Evidence instead of a
-- Memory Entry), not a second, divergent provenance system -- see ADR-0018
-- for why a shared table with a two-owner polymorphic shape was rejected
-- in favor of two structurally-identical, independently-FK-safe tables.

create table evidence_provenance_links (
  id uuid primary key default uuid_generate_v4(),
  evidence_id uuid not null references evidence(id) on delete cascade,
  project_id uuid not null references projects(id) on delete cascade,

  ingestion_event_id uuid references ingestion_events(id) on delete restrict,
  document_id uuid references documents(id) on delete restrict,
  dataset_id uuid references datasets(id) on delete restrict,
  validation_run_id uuid references validation_runs(id) on delete restrict,
  validation_result_id uuid references validation_results(id) on delete restrict,
  schema_mapping_run_id uuid references schema_mapping_runs(id) on delete restrict,
  schema_mapping_result_id uuid references schema_mapping_results(id) on delete restrict,
  mapping_review_id uuid references mapping_reviews(id) on delete restrict,
  canonical_materialization_run_id uuid references canonical_materialization_runs(id) on delete restrict,
  canonical_sample_id uuid references canonical_samples(id) on delete restrict,
  canonical_drillhole_id uuid references canonical_drillholes(id) on delete restrict,
  canonical_drillhole_interval_id uuid references canonical_drillhole_intervals(id) on delete restrict,
  canonical_coordinate_id uuid references canonical_coordinates(id) on delete restrict,
  canonical_assay_result_id uuid references canonical_assay_results(id) on delete restrict,

  source_row_number int,
  source_field_name text,

  created_at timestamptz not null default now(),

  constraint evidence_provenance_exactly_one_target check (
    num_nonnulls(
      ingestion_event_id, document_id, dataset_id, validation_run_id, validation_result_id,
      schema_mapping_run_id, schema_mapping_result_id, mapping_review_id,
      canonical_materialization_run_id, canonical_sample_id, canonical_drillhole_id,
      canonical_drillhole_interval_id, canonical_coordinate_id, canonical_assay_result_id
    ) = 1
  )
);

create index idx_evidence_links_evidence on evidence_provenance_links(evidence_id);
create index idx_evidence_links_project on evidence_provenance_links(project_id);

-- ===== Evidence Conflicts =====
-- Directive B6: conflicting evidence is preserved, never silently dropped
-- or reconciled. This table records the FACT that two evidence rows are
-- known to conflict -- it does not decide which one is "right".

create table evidence_conflicts (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  evidence_id_a uuid not null references evidence(id) on delete restrict,
  evidence_id_b uuid not null references evidence(id) on delete restrict,
  note text,
  created_by uuid references auth.users(id) default auth.uid(),
  created_at timestamptz not null default now(),
  constraint evidence_conflict_distinct_pair check (evidence_id_a <> evidence_id_b)
);

create index idx_evidence_conflicts_project on evidence_conflicts(project_id);
create index idx_evidence_conflicts_a on evidence_conflicts(evidence_id_a);
create index idx_evidence_conflicts_b on evidence_conflicts(evidence_id_b);

-- ===== Uncertainty Assessments =====
-- Directive B7-B9: a simple, deterministic state -- NOT a probability
-- engine. Attaches to either an Evidence row or a Memory Entry (the two
-- kinds of "claim" that exist so far) via a 2-way exactly-one CHECK, the
-- same num_nonnulls pattern used everywhere else in this schema. Append-
-- only: reassessing uncertainty is a NEW row, not an edit -- "current"
-- uncertainty for a subject is simply its most recent assessment by
-- created_at (no branching-prevention complexity here, since there's no
-- notion of "the wrong assessment was appended" the way a memory fact can
-- be "corrected" -- every assessment is a legitimate historical data point).

create table uncertainty_assessments (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  evidence_id uuid references evidence(id) on delete restrict,
  project_memory_entry_id uuid references project_memory_entries(id) on delete restrict,
  state text not null check (state in ('known', 'unknown', 'uncertain', 'conflicting', 'not_assessed')),
  -- source is required whenever state signals a reason is expected
  -- (anything other than 'known') -- enforced below, not left to convention.
  source text check (source in (
    'insufficient_data', 'conflicting_data', 'low_quality_source', 'unresolved_mapping',
    'unresolved_validation', 'sparse_sampling', 'unverified_interpretation'
  )),
  explanation text not null,
  created_by uuid references auth.users(id) default auth.uid(),
  created_at timestamptz not null default now(),
  constraint uncertainty_exactly_one_subject check (num_nonnulls(evidence_id, project_memory_entry_id) = 1),
  constraint uncertainty_source_required_unless_known check (state = 'known' or source is not null)
);

create index idx_uncertainty_project on uncertainty_assessments(project_id);
create index idx_uncertainty_evidence on uncertainty_assessments(evidence_id) where evidence_id is not null;
create index idx_uncertainty_memory_entry on uncertainty_assessments(project_memory_entry_id) where project_memory_entry_id is not null;

-- ===== RLS: identical append-only pattern as every prior table =====

alter table evidence enable row level security;
alter table evidence_provenance_links enable row level security;
alter table evidence_conflicts enable row level security;
alter table uncertainty_assessments enable row level security;

create policy evidence_select on evidence
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy evidence_insert on evidence
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));
-- No UPDATE, no DELETE: fully immutable, same as project_memory_entries.

create policy evidence_links_select on evidence_provenance_links
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy evidence_links_insert on evidence_provenance_links
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy evidence_conflicts_select on evidence_conflicts
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy evidence_conflicts_insert on evidence_conflicts
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy uncertainty_select on uncertainty_assessments
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy uncertainty_insert on uncertainty_assessments
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

-- ===== Integrity triggers =====

-- (a) Evidence supersession: same rules as project_memory_entries
-- (Phase A) -- same project, version = prev+1. The UNIQUE/CHECK
-- constraints above already block branching and self-supersede at the DB
-- level; this trigger covers what a CHECK constraint alone cannot (cross-
-- table project match, version arithmetic).

create or replace function app.validate_evidence_supersedes()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  prev_project_id uuid;
  prev_version int;
begin
  if new.supersedes_evidence_id is null then
    return new;
  end if;

  select project_id, version into prev_project_id, prev_version
  from evidence where id = new.supersedes_evidence_id;

  if prev_project_id is null then
    raise exception 'supersedes_evidence_id % does not exist', new.supersedes_evidence_id;
  end if;
  if prev_project_id is distinct from new.project_id then
    raise exception 'Cannot supersede an evidence row belonging to a different project';
  end if;
  if new.version is distinct from prev_version + 1 then
    raise exception 'version must be exactly one greater than the evidence it supersedes (expected %, got %)', prev_version + 1, new.version;
  end if;

  return new;
end;
$$;

create trigger evidence_validate_supersedes
  before insert on evidence
  for each row execute function app.validate_evidence_supersedes();

-- (b) evidence_provenance_links: project_id must match both the evidence
-- row's project AND the referenced pipeline record's project. Same
-- per-column-branch pattern as app.validate_memory_provenance_link (0010)
-- -- deliberately written out per column rather than dynamic/reflective,
-- consistent with how that function was already reviewed and tested.

create or replace function app.validate_evidence_provenance_link()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  owner_project_id uuid;
  target_project_id uuid;
begin
  select project_id into owner_project_id from evidence where id = new.evidence_id;
  if owner_project_id is null or owner_project_id is distinct from new.project_id then
    raise exception 'project_id does not match the project_id of the referenced evidence row';
  end if;

  if new.ingestion_event_id is not null then
    select project_id into target_project_id from ingestion_events where id = new.ingestion_event_id;
  elsif new.document_id is not null then
    select project_id into target_project_id from documents where id = new.document_id;
  elsif new.dataset_id is not null then
    select project_id into target_project_id from datasets where id = new.dataset_id;
  elsif new.validation_run_id is not null then
    select project_id into target_project_id from validation_runs where id = new.validation_run_id;
  elsif new.validation_result_id is not null then
    select project_id into target_project_id from validation_results where id = new.validation_result_id;
  elsif new.schema_mapping_run_id is not null then
    select project_id into target_project_id from schema_mapping_runs where id = new.schema_mapping_run_id;
  elsif new.schema_mapping_result_id is not null then
    select project_id into target_project_id from schema_mapping_results where id = new.schema_mapping_result_id;
  elsif new.mapping_review_id is not null then
    select project_id into target_project_id from mapping_reviews where id = new.mapping_review_id;
  elsif new.canonical_materialization_run_id is not null then
    select project_id into target_project_id from canonical_materialization_runs where id = new.canonical_materialization_run_id;
  elsif new.canonical_sample_id is not null then
    select project_id into target_project_id from canonical_samples where id = new.canonical_sample_id;
  elsif new.canonical_drillhole_id is not null then
    select project_id into target_project_id from canonical_drillholes where id = new.canonical_drillhole_id;
  elsif new.canonical_drillhole_interval_id is not null then
    select project_id into target_project_id from canonical_drillhole_intervals where id = new.canonical_drillhole_interval_id;
  elsif new.canonical_coordinate_id is not null then
    select project_id into target_project_id from canonical_coordinates where id = new.canonical_coordinate_id;
  elsif new.canonical_assay_result_id is not null then
    select project_id into target_project_id from canonical_assay_results where id = new.canonical_assay_result_id;
  end if;

  if target_project_id is null or target_project_id is distinct from new.project_id then
    raise exception 'project_id does not match the project_id of the referenced provenance target';
  end if;

  return new;
end;
$$;

create trigger evidence_links_validate_provenance
  before insert on evidence_provenance_links
  for each row execute function app.validate_evidence_provenance_link();

-- (c) memory_provenance_links.evidence_id: project_id must match the
-- referenced evidence row's project. The existing app.validate_memory_provenance_link
-- (0010) needs one more branch for the new evidence_id column.

create or replace function app.validate_memory_provenance_link()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  entry_project_id uuid;
  target_project_id uuid;
begin
  select project_id into entry_project_id from project_memory_entries where id = new.project_memory_entry_id;
  if entry_project_id is null or entry_project_id is distinct from new.project_id then
    raise exception 'project_id does not match the project_id of the referenced project_memory_entry';
  end if;

  if new.ingestion_event_id is not null then
    select project_id into target_project_id from ingestion_events where id = new.ingestion_event_id;
  elsif new.document_id is not null then
    select project_id into target_project_id from documents where id = new.document_id;
  elsif new.dataset_id is not null then
    select project_id into target_project_id from datasets where id = new.dataset_id;
  elsif new.validation_run_id is not null then
    select project_id into target_project_id from validation_runs where id = new.validation_run_id;
  elsif new.validation_result_id is not null then
    select project_id into target_project_id from validation_results where id = new.validation_result_id;
  elsif new.schema_mapping_run_id is not null then
    select project_id into target_project_id from schema_mapping_runs where id = new.schema_mapping_run_id;
  elsif new.schema_mapping_result_id is not null then
    select project_id into target_project_id from schema_mapping_results where id = new.schema_mapping_result_id;
  elsif new.mapping_review_id is not null then
    select project_id into target_project_id from mapping_reviews where id = new.mapping_review_id;
  elsif new.canonical_materialization_run_id is not null then
    select project_id into target_project_id from canonical_materialization_runs where id = new.canonical_materialization_run_id;
  elsif new.canonical_sample_id is not null then
    select project_id into target_project_id from canonical_samples where id = new.canonical_sample_id;
  elsif new.canonical_drillhole_id is not null then
    select project_id into target_project_id from canonical_drillholes where id = new.canonical_drillhole_id;
  elsif new.canonical_drillhole_interval_id is not null then
    select project_id into target_project_id from canonical_drillhole_intervals where id = new.canonical_drillhole_interval_id;
  elsif new.canonical_coordinate_id is not null then
    select project_id into target_project_id from canonical_coordinates where id = new.canonical_coordinate_id;
  elsif new.canonical_assay_result_id is not null then
    select project_id into target_project_id from canonical_assay_results where id = new.canonical_assay_result_id;
  elsif new.evidence_id is not null then
    select project_id into target_project_id from evidence where id = new.evidence_id;
  end if;

  if target_project_id is null or target_project_id is distinct from new.project_id then
    raise exception 'project_id does not match the project_id of the referenced provenance target';
  end if;

  return new;
end;
$$;
-- (trigger definition itself, created in 0010, is unchanged -- CREATE OR
-- REPLACE FUNCTION above just updates the function body it points to)

-- (d) evidence_conflicts: both evidence rows must belong to the SAME
-- project as the conflict record and each other.

create or replace function app.validate_evidence_conflict()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  project_a uuid;
  project_b uuid;
begin
  select project_id into project_a from evidence where id = new.evidence_id_a;
  select project_id into project_b from evidence where id = new.evidence_id_b;

  if project_a is null or project_b is null then
    raise exception 'evidence_id_a or evidence_id_b does not exist';
  end if;
  if project_a is distinct from new.project_id or project_b is distinct from new.project_id then
    raise exception 'evidence_conflicts.project_id must match the project of both referenced evidence rows';
  end if;

  return new;
end;
$$;

create trigger evidence_conflicts_validate
  before insert on evidence_conflicts
  for each row execute function app.validate_evidence_conflict();

-- (e) uncertainty_assessments: project_id must match whichever subject
-- (evidence or memory entry) is referenced.

create or replace function app.validate_uncertainty_subject()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  target_project_id uuid;
begin
  if new.evidence_id is not null then
    select project_id into target_project_id from evidence where id = new.evidence_id;
  elsif new.project_memory_entry_id is not null then
    select project_id into target_project_id from project_memory_entries where id = new.project_memory_entry_id;
  end if;

  if target_project_id is null or target_project_id is distinct from new.project_id then
    raise exception 'project_id does not match the project_id of the referenced uncertainty subject';
  end if;

  return new;
end;
$$;

create trigger uncertainty_validate_subject
  before insert on uncertainty_assessments
  for each row execute function app.validate_uncertainty_subject();
