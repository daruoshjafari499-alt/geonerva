-- 0004_ingestion_foundation.sql
-- Sprint 2 / Part 1 — Data Ingestion Foundation.
--
-- Deliberately extends the EXISTING `documents` and `datasets` tables from
-- 0001_init.sql rather than creating new `project_documents`/`project_datasets`
-- tables — those already cover the same concept (a project-scoped uploaded
-- artifact with provenance). See ADR-0009 for the reasoning.

-- ===== documents: add provenance/classification fields =====

alter table documents
  add column if not exists file_name text,
  add column if not exists mime_type text,
  add column if not exists file_size bigint,
  add column if not exists document_type text
    check (document_type in ('report', 'field_note', 'image', 'other')),
  add column if not exists description text,
  add column if not exists sha256_hash text,
  add column if not exists updated_at timestamptz not null default now();

comment on column documents.document_type is
  'Basic classification only (Sprint 2 Part 1) — report/field_note/image/other. Scientific classification (e.g. assay report vs geological log) happens in the Data Validation phase.';

-- ===== datasets: add provenance/classification fields =====

alter table datasets
  add column if not exists file_name text,
  add column if not exists mime_type text,
  add column if not exists file_size bigint,
  add column if not exists dataset_type text
    check (dataset_type in ('csv', 'xlsx', 'xls', 'geospatial', 'other')),
  add column if not exists row_count int,
  add column if not exists column_count int,
  add column if not exists sha256_hash text,
  add column if not exists updated_at timestamptz not null default now();

comment on column datasets.dataset_type is
  'File-format classification only (Sprint 2 Part 1) — NOT a scientific claim. A csv is not assumed to be an assay file; that determination belongs to the Data Validation phase.';

-- Non-unique index for duplicate-hash lookup (informational, not a hard
-- constraint — "do not build complicated deduplication workflows yet").
create index if not exists idx_documents_project_hash on documents(project_id, sha256_hash);
create index if not exists idx_datasets_project_hash on datasets(project_id, sha256_hash);

-- ===== ingestion_events: lightweight provenance/audit trail =====

create table ingestion_events (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  document_id uuid references documents(id) on delete cascade,
  dataset_id uuid references datasets(id) on delete cascade,
  event_type text not null check (event_type in (
    'upload_started', 'upload_completed', 'upload_failed',
    'duplicate_detected', 'metadata_registered'
  )),
  status text not null check (status in ('pending', 'success', 'failed')),
  message text,
  metadata jsonb not null default '{}'::jsonb,
  created_by uuid references auth.users(id),
  created_at timestamptz not null default now(),
  constraint ingestion_events_target_check check (
    document_id is not null or dataset_id is not null
  )
);

create index idx_ingestion_events_project on ingestion_events(project_id);

alter table ingestion_events enable row level security;

-- Read: any project member (incl. viewer) or org owner/admin — same rule as
-- documents/datasets. Insert: project editor/owner or org owner/admin —
-- viewers cannot generate ingestion events (they can't upload, so there's
-- nothing for them to log). No update/delete policy: ingestion_events is an
-- append-only audit trail, immutable once written, same principle as
-- audit_logs in 0001/0002.

create policy ingestion_events_select on ingestion_events
  for select
  using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy ingestion_events_insert on ingestion_events
  for insert
  with check (
    app.current_project_role(project_id) in ('owner', 'editor')
    or app.current_project_org_role(project_id) in ('owner', 'admin')
  );

-- ===== Storage: bucket + path-scoped RLS =====
-- Convention: organizations/{organization_id}/projects/{project_id}/documents/...
--                                                                    /datasets/...
-- Buckets are just rows in storage.buckets — no separate "create bucket" API
-- call needed from a migration.

insert into storage.buckets (id, name, public)
values ('project-files', 'project-files', false)
on conflict (id) do nothing;

-- storage.foldername(name) splits the object path into an array; index 4 is
-- the project_id segment in the convention above ([1]=organizations,
-- [2]=org_id, [3]=projects, [4]=project_id, [5]=documents|datasets).

create policy project_files_select on storage.objects
  for select
  using (
    bucket_id = 'project-files'
    and (
      app.is_project_member(((storage.foldername(name))[4])::uuid)
      or app.current_project_org_role(((storage.foldername(name))[4])::uuid) in ('owner', 'admin')
    )
  );

create policy project_files_insert on storage.objects
  for insert
  with check (
    bucket_id = 'project-files'
    and (
      app.current_project_role(((storage.foldername(name))[4])::uuid) in ('owner', 'editor')
      or app.current_project_org_role(((storage.foldername(name))[4])::uuid) in ('owner', 'admin')
    )
  );

-- No UPDATE or DELETE policy on storage.objects for the 'project-files'
-- bucket: uploaded source files are immutable artifacts (Sprint 2 directive
-- §7). Nobody using an end-user session can overwrite or remove an original
-- upload; only the service role (which bypasses RLS) can, for
-- administrative/GDPR-style deletion handled outside this foundation.
