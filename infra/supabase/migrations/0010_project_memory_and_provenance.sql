-- 0010_project_memory_and_provenance.sql
-- Sprint 3 / Part 2 -- Project Memory & Provenance Graph Foundation.
--
-- Deliberately does NOT duplicate the pipeline tables that already
-- constitute project memory for their own stage (validation_runs,
-- mapping_reviews, canonical_materialization_runs, etc.) -- those already
-- form a working relational provenance chain via their existing foreign
-- keys. This migration adds only what's genuinely missing: (1) a place to
-- record facts/notes/decisions that are not already a first-class row
-- somewhere else, and (2) a controlled way to link such a fact back to any
-- existing pipeline record. See ADR-0017.
--
-- Includes Phase A hardening (never applied live before this hardening, so
-- folded in directly rather than layered as a second migration -- see
-- ADR-0018): lineage is enforced LINEAR (one successor max per entry, no
-- self-supersede), making "current version" deterministic by construction
-- rather than a MAX(version) tiebreak among possible siblings.

-- ===== Project Memory Entries =====
-- Fully immutable once inserted (no UPDATE/DELETE policy at all, stricter
-- even than the narrow status-UPDATE some pipeline *_runs tables allow).
-- Correcting a fact means inserting a NEW row with supersedes_entry_id
-- pointing at the old one -- the old row is never touched.

create table project_memory_entries (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  entry_type text not null check (entry_type in (
    'project_note', 'observation', 'human_decision', 'derived_fact'
  )),
  title text not null,
  content jsonb not null default '{}'::jsonb,
  -- Simple, deterministic status ONLY -- Sprint 3 Part 3 owns
  -- confidence/uncertainty scoring, not this table (directive §13).
  status text not null default 'active' check (status in ('active', 'retracted')),
  supersedes_entry_id uuid references project_memory_entries(id) on delete restrict,
  version int not null default 1,
  reason text,  -- why this entry/version was created, esp. when superseding
  created_by uuid references auth.users(id) default auth.uid(),
  created_at timestamptz not null default now(),
  constraint project_memory_version_positive check (version >= 1),
  -- Hardening (Sprint 3 Part 2 Phase A, A1/A3): an entry can never supersede
  -- itself, and lineage must stay LINEAR -- V1 -> V2 -> V3, never
  -- V1 -> V2A / V1 -> V2B. A plain UNIQUE constraint on a nullable column
  -- is exactly the right tool here: Postgres allows any number of NULLs
  -- (every root entry, which has no predecessor) but permits at most one
  -- row per non-null value -- i.e. at most one direct successor per entry.
  -- This migration was never applied to a real environment, so hardening
  -- it in place (rather than layering a second migration on top of
  -- something that was never live) is the minimal-footprint choice; see
  -- ADR-0018.
  constraint project_memory_no_self_supersede check (supersedes_entry_id is null or supersedes_entry_id <> id),
  constraint project_memory_one_successor unique (supersedes_entry_id)
);

create index idx_memory_entries_project on project_memory_entries(project_id);
create index idx_memory_entries_supersedes on project_memory_entries(supersedes_entry_id);
create index idx_memory_entries_type on project_memory_entries(entry_type);

-- ===== Provenance Links =====
-- A memory entry can point at exactly one specific pipeline record per
-- link row (a memory entry may have several link rows -- one per
-- referenced record). Each possible target gets its own real, enforced FK
-- column rather than a single untyped (ref_type, ref_id) pair -- exactly
-- one of these columns is non-null per row, enforced by the CHECK below
-- using Postgres's built-in num_nonnulls().
--
-- source_row_number/source_field_name are plain columns (not a 15th FK
-- target) for the common tabular case "this fact is about row 12, column
-- Au of this dataset" -- meaningful only alongside dataset_id.
--
-- Coverage is deliberately not exhaustive of every conceivable future
-- pipeline table -- ingestion_events, documents, datasets, validation
-- runs/results, schema mapping results, mapping reviews, canonical
-- materialization runs, and all five canonical entity tables are covered
-- now; a future pipeline stage adds one more nullable column following this
-- exact pattern, not a redesign.

create table memory_provenance_links (
  id uuid primary key default uuid_generate_v4(),
  project_memory_entry_id uuid not null references project_memory_entries(id) on delete cascade,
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

  constraint memory_provenance_exactly_one_target check (
    num_nonnulls(
      ingestion_event_id, document_id, dataset_id, validation_run_id, validation_result_id,
      schema_mapping_run_id, schema_mapping_result_id, mapping_review_id,
      canonical_materialization_run_id, canonical_sample_id, canonical_drillhole_id,
      canonical_drillhole_interval_id, canonical_coordinate_id, canonical_assay_result_id
    ) = 1
  )
);

create index idx_memory_links_entry on memory_provenance_links(project_memory_entry_id);
create index idx_memory_links_project on memory_provenance_links(project_id);
create index idx_memory_links_dataset on memory_provenance_links(dataset_id) where dataset_id is not null;
create index idx_memory_links_canonical_assay on memory_provenance_links(canonical_assay_result_id) where canonical_assay_result_id is not null;

-- ===== RLS: same append-only pattern as mapping_reviews (0008) =====

alter table project_memory_entries enable row level security;
alter table memory_provenance_links enable row level security;

create policy memory_entries_select on project_memory_entries
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy memory_entries_insert on project_memory_entries
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));
-- No UPDATE, no DELETE policy: fully immutable for every role.

create policy memory_links_select on memory_provenance_links
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy memory_links_insert on memory_provenance_links
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));
-- No UPDATE, no DELETE policy here either.

-- ===== Cross-project integrity =====
-- (a) A memory entry that supersedes another must supersede one in the
-- SAME project -- otherwise a project's memory lineage could be hijacked
-- to point into another project's history.

create or replace function app.validate_memory_entry_supersedes()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  prev_project_id uuid;
  prev_version int;
begin
  if new.supersedes_entry_id is null then
    return new;
  end if;

  select project_id, version into prev_project_id, prev_version
  from project_memory_entries where id = new.supersedes_entry_id;

  if prev_project_id is null then
    raise exception 'supersedes_entry_id % does not exist', new.supersedes_entry_id;
  end if;
  if prev_project_id is distinct from new.project_id then
    raise exception 'Cannot supersede a project_memory_entries row belonging to a different project';
  end if;
  if new.version is distinct from prev_version + 1 then
    raise exception 'version must be exactly one greater than the entry it supersedes (expected %, got %)', prev_version + 1, new.version;
  end if;

  return new;
end;
$$;

create trigger memory_entries_validate_supersedes
  before insert on project_memory_entries
  for each row execute function app.validate_memory_entry_supersedes();

-- (b) A derived_fact entry must have at least one provenance link --
-- "Derived facts ... نباید بدون Evidence وارد Memory شوند" (directive §5).
-- Deferred to end-of-transaction so the API can insert the memory entry and
-- its link(s) together and have this check see both.

create or replace function app.validate_derived_fact_has_evidence()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  entry_type_val text;
  link_count int;
begin
  select entry_type into entry_type_val from project_memory_entries where id = new.project_memory_entry_id;
  -- Only enforced for derived_fact entries; project_note/observation/
  -- human_decision may reasonably stand without a specific pipeline anchor
  -- (e.g. a general project note).
  if entry_type_val is distinct from 'derived_fact' then
    return null; -- constraint triggers ignore the return value for non-row-modifying purposes here
  end if;

  select count(*) into link_count
  from memory_provenance_links
  where project_memory_entry_id = new.project_memory_entry_id;

  if link_count < 1 then
    raise exception 'a derived_fact memory entry (%) requires at least one provenance link', new.project_memory_entry_id;
  end if;

  return null;
end;
$$;

create constraint trigger memory_entries_derived_fact_evidence
  after insert on memory_provenance_links
  deferrable initially deferred
  for each row execute function app.validate_derived_fact_has_evidence();

-- Same check must also fire if a derived_fact entry is inserted with NO
-- links at all in the transaction (the trigger above only fires when a
-- link is inserted). A deferred constraint trigger on the entries table
-- itself, checking at commit time, closes that gap.

create or replace function app.validate_derived_fact_has_evidence_on_entry()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  link_count int;
begin
  if new.entry_type is distinct from 'derived_fact' then
    return null;
  end if;

  select count(*) into link_count
  from memory_provenance_links
  where project_memory_entry_id = new.id;

  if link_count < 1 then
    raise exception 'a derived_fact memory entry (%) requires at least one provenance link', new.id;
  end if;

  return null;
end;
$$;

create constraint trigger memory_entries_derived_fact_evidence_self
  after insert on project_memory_entries
  deferrable initially deferred
  for each row execute function app.validate_derived_fact_has_evidence_on_entry();

-- (c) memory_provenance_links: project_id must match both the memory
-- entry's project AND the referenced pipeline record's project. Checking
-- the entry side is a simple lookup; checking "whichever of the 14 columns
-- is non-null" is an explicit branch per column -- verbose but each branch
-- is a real, direct FK-backed lookup, not a dynamic/reflective query.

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
  end if;

  if target_project_id is null or target_project_id is distinct from new.project_id then
    raise exception 'project_id does not match the project_id of the referenced provenance target';
  end if;

  return new;
end;
$$;

create trigger memory_links_validate_provenance
  before insert on memory_provenance_links
  for each row execute function app.validate_memory_provenance_link();
