-- GeoNerva Sprint 5 / Part 1 / Phase D
-- STATUS: DRAFT / NOT FOR EXECUTION
-- This file is documentation only. It must not be applied automatically.
-- No Supabase environment has been changed by this file.

-- Existing projects, canonical_* tables and evidence table are reused.
-- Names and constraints require Product Owner/DB review before any migration.

create table scientific_analysis_requests (
  request_id text primary key,
  project_id uuid not null references projects(id) on delete cascade,
  payload jsonb not null,
  created_at timestamptz not null default now()
);

create table scientific_algorithm_executions (
  execution_id uuid primary key,
  project_id uuid not null references projects(id) on delete cascade,
  algorithm_id text not null,
  algorithm_version text not null,
  input_schema_id text not null,
  input_schema_version text not null,
  input_manifest jsonb not null,
  input_snapshot_hash text not null,
  parameter_hash text not null,
  parameters jsonb not null default '{}'::jsonb,
  environment jsonb not null,
  status text not null check (status in ('created','validating','requested','validated','running','completed','completed_with_warnings','partial','blocked','failed','cancelled')),
  readiness_status text check (readiness_status in ('ready','ready_with_limitations','blocked')),
  execution_configuration_hash text,
  output_schema_id text,
  output_schema_version text,
  output_hash text,
  output_payload jsonb,
  warnings jsonb not null default '[]'::jsonb,
  limitations jsonb not null default '[]'::jsonb,
  provenance jsonb not null default '{}'::jsonb,
  created_by uuid references auth.users(id) default auth.uid(),
  created_at timestamptz not null default now(),
  completed_at timestamptz,
  supersedes_execution_id uuid references scientific_algorithm_executions(execution_id) on delete restrict,
  unique (execution_id, project_id)
);

create table scientific_execution_contexts (
  context_id text primary key,
  execution_id uuid not null references scientific_algorithm_executions(execution_id) on delete restrict,
  project_id uuid not null references projects(id) on delete cascade,
  payload jsonb not null,
  created_at timestamptz not null default now(),
  unique (context_id, execution_id)
);

create table scientific_execution_stage_traces (
  id uuid primary key default gen_random_uuid(),
  execution_id uuid not null references scientific_algorithm_executions(execution_id) on delete restrict,
  project_id uuid not null references projects(id) on delete cascade,
  stage_index int not null check (stage_index >= 1),
  stage_name text not null,
  status text not null check (status in ('pending','running','completed','completed_with_warnings','blocked','failed','skipped')),
  payload jsonb not null,
  created_at timestamptz not null default now(),
  unique (execution_id, stage_index)
);

create table scientific_analysis_results (
  result_id uuid primary key,
  execution_id uuid not null unique references scientific_algorithm_executions(execution_id) on delete restrict,
  project_id uuid not null references projects(id) on delete cascade,
  output_payload jsonb not null,
  output_hash text not null,
  output_schema_id text not null,
  output_schema_version text not null,
  scientific_status text not null check (scientific_status in ('ready','ready_with_limitations')),
  review_status text not null check (review_status in ('unreviewed','accepted','rejected','revision_requested')),
  warnings jsonb not null default '[]'::jsonb,
  limitations jsonb not null default '[]'::jsonb,
  provenance jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table scientific_evidence_references (
  reference_id text primary key,
  project_id uuid not null references projects(id) on delete cascade,
  evidence_id uuid not null references evidence(id) on delete restrict,
  evidence_version int not null check (evidence_version >= 1),
  target_type text not null,
  target_id uuid not null,
  relation text not null check (relation in ('SUPPORTS','CONTRADICTS','INFORMS','DERIVED_FROM')),
  reason text not null,
  provenance jsonb not null default '{}'::jsonb,
  actor_reference text,
  created_at timestamptz not null default now()
);

create table scientific_review_events (
  review_event_id text primary key,
  project_id uuid not null references projects(id) on delete cascade,
  target_type text not null,
  target_id uuid not null,
  target_version int not null check (target_version >= 1),
  decision text not null check (decision in ('ACCEPT','REJECT','REQUEST_REVISION','NEEDS_MORE_DATA')),
  reason text not null,
  reviewer_reference text not null,
  review_timestamp timestamptz not null default now(),
  evidence_references jsonb not null default '[]'::jsonb,
  supersedes_review_event_id text references scientific_review_events(review_event_id) on delete restrict,
  unique (supersedes_review_event_id)
);

-- Every table requires the established project-member SELECT and owner/editor
-- INSERT policies, no UPDATE/DELETE policies, and SECURITY DEFINER project-match
-- triggers. Those policies/triggers are intentionally not executed in this draft.
-- A future atomic RPC should insert execution + context + trace + result in one
-- transaction; direct REST writes are not a replacement for transaction safety.
