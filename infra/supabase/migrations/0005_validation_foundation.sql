-- 0005_validation_foundation.sql
-- Sprint 2 / Part 2 — Data Validation Engine (schema only; the engine itself
-- is Python code in services/api/app/validation/).
--
-- No organization_id column on either table, same reasoning as ADR-0009:
-- derive it via project_id -> projects.organization_id rather than
-- duplicating a value that could drift. `project_id` IS duplicated onto
-- validation_results (in addition to validation_run_id) so its RLS doesn't
-- need a join through validation_runs — same precedent as ingestion_events
-- in 0004.

create table validation_runs (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  document_id uuid references documents(id) on delete cascade,
  dataset_id uuid references datasets(id) on delete cascade,
  validation_type text not null check (validation_type in (
    'file', 'structural', 'data_quality', 'assay', 'coordinate', 'drillhole', 'full'
  )),
  status text not null default 'pending' check (status in (
    'pending', 'running', 'passed', 'warning', 'failed'
  )),
  started_at timestamptz,
  completed_at timestamptz,
  created_by uuid references auth.users(id),
  summary jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  constraint validation_runs_target_check check (
    document_id is not null or dataset_id is not null
  )
);

create index idx_validation_runs_project on validation_runs(project_id);
create index idx_validation_runs_dataset on validation_runs(dataset_id);
create index idx_validation_runs_document on validation_runs(document_id);

create table validation_results (
  id uuid primary key default uuid_generate_v4(),
  validation_run_id uuid not null references validation_runs(id) on delete cascade,
  project_id uuid not null references projects(id) on delete cascade,
  severity text not null check (severity in ('info', 'warning', 'error')),
  category text not null,
  rule_code text not null,
  message text not null,
  field_name text,
  row_number int,
  value_reference text,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index idx_validation_results_run on validation_results(validation_run_id);
create index idx_validation_results_project on validation_results(project_id);
create index idx_validation_results_severity on validation_results(severity);

alter table validation_runs enable row level security;
alter table validation_results enable row level security;

-- Same read/write split as ingestion_events: any project member (incl.
-- viewer) can read validation history; only editor/owner (or org
-- owner/admin) can trigger a run or write results. No UPDATE/DELETE policy
-- for end users on either table — re-validating creates a NEW run rather
-- than mutating a past one, preserving history for Project Memory (§15).

create policy validation_runs_select on validation_runs
  for select
  using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy validation_runs_insert on validation_runs
  for insert
  with check (
    app.current_project_role(project_id) in ('owner', 'editor')
    or app.current_project_org_role(project_id) in ('owner', 'admin')
  );

-- Allowed narrowly: the engine needs to move a run from pending -> running
-- -> passed/warning/failed and set completed_at/summary as it executes.
-- Still gated by the same editor/owner check as insert — a viewer can never
-- reach this path because they can never create the run to begin with.
create policy validation_runs_update on validation_runs
  for update
  using (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'))
  with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy validation_results_select on validation_results
  for select
  using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy validation_results_insert on validation_results
  for insert
  with check (
    app.current_project_role(project_id) in ('owner', 'editor')
    or app.current_project_org_role(project_id) in ('owner', 'admin')
  );

-- No delete policy anywhere in this migration: validation history is
-- append-only, same principle as audit_logs and ingestion_events.
