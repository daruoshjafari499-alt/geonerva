-- 0009_canonical_data_foundation.sql
-- Sprint 3 / Part 1 -- Canonical Data Model & Materialization.
--
-- Materializes ONLY human-approved mappings (mapping_reviews.decision =
-- 'approve', per the effective-status computation in app/review/status.py)
-- into a standard, queryable, provenance-linked representation. Source
-- files/rows are never touched by anything in this migration -- every
-- canonical row points back to exactly where it came from.
--
-- Same established patterns reused (not reinvented): app.* RLS helper
-- functions, project_id duplicated for direct RLS, identity/provenance
-- validated by a trigger, append-only (no UPDATE/DELETE policy for any
-- role) -- matching mapping_reviews (0008) since canonical data has the
-- same "immutable historical fact" character as a human review decision.

-- ===== Materialization run (one per materialization attempt) =====

create table canonical_materialization_runs (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  dataset_id uuid references datasets(id) on delete set null,
  schema_mapping_run_id uuid references schema_mapping_runs(id) on delete set null,
  status text not null default 'pending' check (status in ('pending', 'running', 'completed', 'failed')),
  created_by uuid references auth.users(id) default auth.uid(),
  started_at timestamptz,
  completed_at timestamptz,
  -- Records which source fields WERE materialized (approved) and which
  -- were skipped (still pending/rejected) -- so "why is this sample missing
  -- its Au value" is always answerable from this row alone.
  summary jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index idx_canonical_runs_project on canonical_materialization_runs(project_id);
create index idx_canonical_runs_dataset on canonical_materialization_runs(dataset_id);

-- ===== Canonical entities =====
-- Every entity carries the same provenance quartet: dataset_id (which file),
-- schema_mapping_result_id (which approved mapping decision produced this
-- value), source_row_number (which row in that file), and
-- canonical_materialization_run_id (which materialization attempt). That
-- quartet answers "where did this data come from?" for any canonical row
-- without needing a separate provenance table (Part 2 of this Sprint will
-- build the full bidirectional Project Memory graph on top of this).

create table canonical_samples (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  dataset_id uuid not null references datasets(id) on delete restrict,
  schema_mapping_result_id uuid not null references schema_mapping_results(id) on delete restrict,
  canonical_materialization_run_id uuid not null references canonical_materialization_runs(id) on delete restrict,
  source_row_number int not null,
  sample_id_raw text not null,
  created_at timestamptz not null default now()
);

create index idx_canonical_samples_project on canonical_samples(project_id);
create index idx_canonical_samples_dataset on canonical_samples(dataset_id);
create index idx_canonical_samples_sample_id on canonical_samples(sample_id_raw);

create table canonical_drillholes (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  dataset_id uuid not null references datasets(id) on delete restrict,
  schema_mapping_result_id uuid not null references schema_mapping_results(id) on delete restrict,
  canonical_materialization_run_id uuid not null references canonical_materialization_runs(id) on delete restrict,
  source_row_number int not null,
  hole_id_raw text not null,
  created_at timestamptz not null default now()
);

create index idx_canonical_drillholes_project on canonical_drillholes(project_id);
create index idx_canonical_drillholes_hole_id on canonical_drillholes(hole_id_raw);

create table canonical_drillhole_intervals (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  canonical_drillhole_id uuid not null references canonical_drillholes(id) on delete restrict,
  dataset_id uuid not null references datasets(id) on delete restrict,
  schema_mapping_result_id uuid not null references schema_mapping_results(id) on delete restrict,
  canonical_materialization_run_id uuid not null references canonical_materialization_runs(id) on delete restrict,
  source_row_number int not null,
  from_depth_raw text not null,
  to_depth_raw text not null,
  from_depth numeric,  -- NULL if from_depth_raw wasn't a clean number -- never guessed
  to_depth numeric,
  created_at timestamptz not null default now()
);

create index idx_canonical_intervals_project on canonical_drillhole_intervals(project_id);
create index idx_canonical_intervals_hole on canonical_drillhole_intervals(canonical_drillhole_id);

-- Coordinates are polymorphic (can belong to a sample or a drillhole) via
-- owner_type/owner_id rather than two near-identical tables -- reversible,
-- documented choice (ADR-0016). No geometry column here: PostGIS geometry
-- construction from lat/lon/easting/northing requires a known CRS, and
-- guessing one is explicitly forbidden. That step is Sprint 3 Part 4's job,
-- once a human has resolved CRS_NOT_DECLARED (Part 2's own finding).

create table canonical_coordinates (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  owner_type text not null check (owner_type in ('sample', 'drillhole')),
  owner_id uuid not null,
  dataset_id uuid not null references datasets(id) on delete restrict,
  canonical_materialization_run_id uuid not null references canonical_materialization_runs(id) on delete restrict,
  source_row_number int not null,
  latitude_raw text,
  longitude_raw text,
  easting_raw text,
  northing_raw text,
  crs_declared text,  -- NULL if no CRS column was found in the source -- never inferred
  spatial_status text not null check (spatial_status in ('complete', 'crs_missing')),
  created_at timestamptz not null default now()
);

create index idx_canonical_coordinates_project on canonical_coordinates(project_id);
create index idx_canonical_coordinates_owner on canonical_coordinates(owner_type, owner_id);

-- Assay results: the taxonomy decision from this conversation. value_raw is
-- ALWAYS populated verbatim. value_numeric is populated if and only if the
-- raw value parsed as a clean, unqualified number -- a qualified/censored
-- value NEVER produces a value_numeric, not even the threshold number
-- ("<0.01" does not become 0.01). See ADR-0016.

create table canonical_assay_results (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  canonical_sample_id uuid not null references canonical_samples(id) on delete restrict,
  dataset_id uuid not null references datasets(id) on delete restrict,
  schema_mapping_result_id uuid not null references schema_mapping_results(id) on delete restrict,
  canonical_materialization_run_id uuid not null references canonical_materialization_runs(id) on delete restrict,
  source_row_number int not null,
  canonical_field text not null,  -- e.g. 'assay.gold' -- validated against the Canonical Schema Registry in application code
  value_raw text not null,
  value_numeric numeric,
  unit text,
  is_qualified boolean not null default false,
  censoring_type text check (censoring_type in ('below_detection', 'above_detection', 'non_detect', 'unknown')),
  created_at timestamptz not null default now(),
  constraint canonical_assay_qualified_consistency check (
    (is_qualified = false and censoring_type is null)
    or (is_qualified = true and censoring_type is not null and value_numeric is null)
  )
);

create index idx_canonical_assay_project on canonical_assay_results(project_id);
create index idx_canonical_assay_sample on canonical_assay_results(canonical_sample_id);
create index idx_canonical_assay_field on canonical_assay_results(canonical_field);

-- Reserved for Sprint 3 Part 4 (GIS Project Intelligence Foundation) --
-- table exists now so the FK shape is stable, but nothing materializes into
-- it in Part 1.

create table canonical_spatial_objects (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  object_type text not null check (object_type in ('project_boundary', 'tenement', 'other')),
  dataset_id uuid references datasets(id) on delete set null,
  canonical_materialization_run_id uuid references canonical_materialization_runs(id) on delete set null,
  name text,
  crs_declared text,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index idx_canonical_spatial_objects_project on canonical_spatial_objects(project_id);

-- ===== RLS: identical pattern to mapping_reviews (0008) =====
-- Canonical data is append-only/immutable, same "historical fact" character
-- as a human review decision -- no UPDATE, no DELETE, for any role.

alter table canonical_materialization_runs enable row level security;
alter table canonical_samples enable row level security;
alter table canonical_drillholes enable row level security;
alter table canonical_drillhole_intervals enable row level security;
alter table canonical_coordinates enable row level security;
alter table canonical_assay_results enable row level security;
alter table canonical_spatial_objects enable row level security;

create policy canonical_runs_select on canonical_materialization_runs
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy canonical_runs_insert on canonical_materialization_runs
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));
-- Narrow UPDATE, same reasoning as validation_runs (0005/0006): the engine
-- needs to move a run pending -> running -> completed/failed. Identity
-- fields are protected by trigger below, same as validation_runs.
create policy canonical_runs_update on canonical_materialization_runs
  for update
  using (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'))
  with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy canonical_samples_select on canonical_samples
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy canonical_samples_insert on canonical_samples
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy canonical_drillholes_select on canonical_drillholes
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy canonical_drillholes_insert on canonical_drillholes
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy canonical_intervals_select on canonical_drillhole_intervals
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy canonical_intervals_insert on canonical_drillhole_intervals
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy canonical_coordinates_select on canonical_coordinates
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy canonical_coordinates_insert on canonical_coordinates
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy canonical_assay_select on canonical_assay_results
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy canonical_assay_insert on canonical_assay_results
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy canonical_spatial_objects_select on canonical_spatial_objects
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy canonical_spatial_objects_insert on canonical_spatial_objects
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

-- ===== Identity-protection trigger for canonical_materialization_runs =====
-- Same pattern as validation_runs (0006) / schema_mapping_runs (0007).

create or replace function app.prevent_canonical_run_identity_change()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if new.project_id is distinct from old.project_id
     or new.created_by is distinct from old.created_by
     or new.created_at is distinct from old.created_at
  then
    raise exception 'Cannot modify project_id, created_by, or created_at on an existing canonical_materialization_runs row';
  end if;
  if new.dataset_id is distinct from old.dataset_id and new.dataset_id is not null then
    raise exception 'Cannot reassign dataset_id on an existing canonical_materialization_runs row';
  end if;
  return new;
end;
$$;

create trigger canonical_runs_protect_identity
  before update on canonical_materialization_runs
  for each row execute function app.prevent_canonical_run_identity_change();

-- ===== Provenance-consistency guards =====
-- Same class of defense-in-depth as mapping_reviews' project-match trigger
-- (0008): every canonical row's project_id must match the project_id of
-- the schema_mapping_result it claims to be derived from. Without this, an
-- editor could satisfy the top-level RLS check with their own project_id
-- while citing another project's mapping result as the source.

create or replace function app.validate_canonical_provenance()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  target_project_id uuid;
begin
  select project_id into target_project_id
  from schema_mapping_results
  where id = new.schema_mapping_result_id;

  if target_project_id is null or target_project_id is distinct from new.project_id then
    raise exception 'project_id does not match the project_id of the referenced schema_mapping_result';
  end if;

  return new;
end;
$$;

create trigger canonical_samples_validate_provenance
  before insert on canonical_samples
  for each row execute function app.validate_canonical_provenance();

create trigger canonical_drillholes_validate_provenance
  before insert on canonical_drillholes
  for each row execute function app.validate_canonical_provenance();

create trigger canonical_intervals_validate_provenance
  before insert on canonical_drillhole_intervals
  for each row execute function app.validate_canonical_provenance();

create trigger canonical_assay_validate_provenance
  before insert on canonical_assay_results
  for each row execute function app.validate_canonical_provenance();

-- canonical_coordinates has no schema_mapping_result_id (it's polymorphic
-- across possibly multiple source columns/mappings for one row), so it
-- gets a lighter check: project_id must match its dataset_id's project.

create or replace function app.validate_canonical_coordinate_provenance()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  target_project_id uuid;
begin
  select project_id into target_project_id from datasets where id = new.dataset_id;
  if target_project_id is null or target_project_id is distinct from new.project_id then
    raise exception 'project_id does not match the project_id of the referenced dataset';
  end if;
  return new;
end;
$$;

create trigger canonical_coordinates_validate_provenance
  before insert on canonical_coordinates
  for each row execute function app.validate_canonical_coordinate_provenance();
