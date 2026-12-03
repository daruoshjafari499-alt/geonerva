-- 0007_schema_mapping.sql
-- Sprint 2 / Part 3 -- Data Normalization & Scientific Schema Mapping.
--
-- Naming follows the repository's established convention (validation_runs /
-- validation_results in 0005) rather than the directive's literal suggested
-- names. Same reasoning as ADR-0009: no organization_id column (derived via
-- project_id), project_id duplicated onto the *_results table for direct
-- RLS (same precedent as validation_results/ingestion_events).

create table schema_mapping_runs (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  dataset_id uuid references datasets(id) on delete set null,
  document_id uuid references documents(id) on delete set null,
  validation_run_id uuid references validation_runs(id) on delete set null,
  status text not null default 'pending' check (status in (
    'pending', 'running', 'completed', 'failed'
  )),
  created_by uuid references auth.users(id),
  started_at timestamptz,
  completed_at timestamptz,
  summary jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index idx_schema_mapping_runs_project on schema_mapping_runs(project_id);
create index idx_schema_mapping_runs_dataset on schema_mapping_runs(dataset_id);

create table schema_mapping_results (
  id uuid primary key default uuid_generate_v4(),
  schema_mapping_run_id uuid not null references schema_mapping_runs(id) on delete cascade,
  project_id uuid not null references projects(id) on delete cascade,
  source_field text not null,
  canonical_field text,
  semantic_category text,
  source_type text,
  canonical_type text,
  source_unit text,
  canonical_unit text,
  mapping_method text not null check (mapping_method in (
    'exact_normalized_alias', 'context_inferred', 'unresolved'
  )),
  confidence text not null check (confidence in ('high', 'medium', 'low')),
  status text not null default 'suggested' check (status in (
    'suggested', 'confirmed', 'rejected', 'needs_review'
  )),
  reason text not null,
  reviewed_by uuid references auth.users(id),
  reviewed_at timestamptz,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index idx_schema_mapping_results_run on schema_mapping_results(schema_mapping_run_id);
create index idx_schema_mapping_results_project on schema_mapping_results(project_id);

alter table schema_mapping_runs enable row level security;
alter table schema_mapping_results enable row level security;

-- Same read/write split as validation_runs/validation_results: any project
-- member can read; only editor/owner (or org owner/admin) can trigger a run
-- or write/confirm/reject/review a result. Viewers cannot confirm or reject
-- (directive §16) -- they have no write policy on schema_mapping_results at
-- all, so this is enforced at the DB layer, not just hidden in the UI.

create policy schema_mapping_runs_select on schema_mapping_runs
  for select
  using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy schema_mapping_runs_insert on schema_mapping_runs
  for insert
  with check (
    app.current_project_role(project_id) in ('owner', 'editor')
    or app.current_project_org_role(project_id) in ('owner', 'admin')
  );

create policy schema_mapping_runs_update on schema_mapping_runs
  for update
  using (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'))
  with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy schema_mapping_results_select on schema_mapping_results
  for select
  using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy schema_mapping_results_insert on schema_mapping_results
  for insert
  with check (
    app.current_project_role(project_id) in ('owner', 'editor')
    or app.current_project_org_role(project_id) in ('owner', 'admin')
  );

-- The confirm/reject/needs_review workflow (directive §16-17) is an UPDATE
-- of status/reviewed_by/reviewed_at -- gated the same as insert. Identity
-- fields (schema_mapping_run_id, project_id, source_field) are protected by
-- trigger below, same pattern as ADR-0013/0006 for validation_runs.

create policy schema_mapping_results_update on schema_mapping_results
  for update
  using (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'))
  with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create or replace function app.prevent_mapping_result_identity_change()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if new.project_id is distinct from old.project_id
     or new.schema_mapping_run_id is distinct from old.schema_mapping_run_id
     or new.source_field is distinct from old.source_field
     or new.created_at is distinct from old.created_at
  then
    raise exception 'Cannot modify project_id, schema_mapping_run_id, source_field, or created_at on an existing schema_mapping_results row';
  end if;
  return new;
end;
$$;

create trigger schema_mapping_results_protect_identity
  before update on schema_mapping_results
  for each row execute function app.prevent_mapping_result_identity_change();

-- Same identity-protection pattern applied to schema_mapping_runs (learned
-- from the validation_runs hardening in 0006 -- applied here from the start
-- rather than as a follow-up fix).

create or replace function app.prevent_mapping_run_identity_change()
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
    raise exception 'Cannot modify project_id, created_by, or created_at on an existing schema_mapping_runs row';
  end if;
  if new.dataset_id is distinct from old.dataset_id and new.dataset_id is not null then
    raise exception 'Cannot reassign dataset_id on an existing schema_mapping_runs row';
  end if;
  if new.document_id is distinct from old.document_id and new.document_id is not null then
    raise exception 'Cannot reassign document_id on an existing schema_mapping_runs row';
  end if;
  return new;
end;
$$;

create trigger schema_mapping_runs_protect_identity
  before update on schema_mapping_runs
  for each row execute function app.prevent_mapping_run_identity_change();

-- No DELETE policy on either table: mapping history is append-only, same
-- principle as validation_runs/validation_results.
