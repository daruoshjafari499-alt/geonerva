-- tests/db/002_ingestion_rls.sql
-- pgTAP suite for Sprint 2 / Part 1 (0004_ingestion_foundation.sql):
-- documents/datasets provenance columns, ingestion_events, and storage.objects
-- path-scoped RLS for the 'project-files' bucket.
--
-- Executed and passing 11/11 against the real Geonerva Supabase project on
-- 2026-09-12 -- see tests/db/README.md for the run log.

begin;
select plan(11);

create extension if not exists pgtap;

insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-0000000001a1', 'owner-a2@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000001a2', 'editor-a2@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000001a3', 'viewer-a2@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000001b1', 'owner-b2@tenant-b.test');

insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000001aa', 'Tenant A2 Org', '00000000-0000-0000-0000-0000000001a1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000001aa', '00000000-0000-0000-0000-0000000001a1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000001aa', '10000000-0000-0000-0000-0000000001aa', 'Project A2', '00000000-0000-0000-0000-0000000001a1');
insert into project_members (project_id, user_id, role) values
  ('20000000-0000-0000-0000-0000000001aa', '00000000-0000-0000-0000-0000000001a1', 'owner'),
  ('20000000-0000-0000-0000-0000000001aa', '00000000-0000-0000-0000-0000000001a2', 'editor'),
  ('20000000-0000-0000-0000-0000000001aa', '00000000-0000-0000-0000-0000000001a3', 'viewer');

insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000001bb', 'Tenant B2 Org', '00000000-0000-0000-0000-0000000001b1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000001bb', '00000000-0000-0000-0000-0000000001b1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000001bb', '10000000-0000-0000-0000-0000000001bb', 'Project B2', '00000000-0000-0000-0000-0000000001b1');

-- Seed one existing document (bypasses RLS -- inserted as the migration/owner role).
insert into documents (id, project_id, title, storage_path, format, file_name, mime_type, file_size, document_type, uploaded_by)
values (
  '40000000-0000-0000-0000-0000000001aa', '20000000-0000-0000-0000-0000000001aa', 'Seed report',
  'organizations/10000000-0000-0000-0000-0000000001aa/projects/20000000-0000-0000-0000-0000000001aa/documents/seed.pdf',
  'pdf', 'seed.pdf', 'application/pdf', 1024, 'report', '00000000-0000-0000-0000-0000000001a1'
);

create or replace function test_as(p_user uuid) returns void as $$
begin
  perform set_config('request.jwt.claim.sub', p_user::text, true);
  perform set_config('role', 'authenticated', true);
end;
$$ language plpgsql;

-- ===== 1. Cross-org isolation on new tables/storage =====

select test_as('00000000-0000-0000-0000-0000000001b1'); -- Tenant B owner

select is(
  (select count(*) from documents where project_id = '20000000-0000-0000-0000-0000000001aa'),
  0::bigint,
  'Tenant B owner cannot see Tenant A2 documents'
);

select throws_ok(
  $$ insert into storage.objects (bucket_id, name) values
     ('project-files', 'organizations/10000000-0000-0000-0000-0000000001aa/projects/20000000-0000-0000-0000-0000000001aa/documents/hack.pdf') $$,
  null,
  null,
  'Tenant B owner cannot insert a storage object into Tenant A2 project path'
);

-- ===== 2. Viewer is read-only on ingestion tables/storage =====

select test_as('00000000-0000-0000-0000-0000000001a3'); -- viewer

select is(
  (select count(*) from documents where project_id = '20000000-0000-0000-0000-0000000001aa'),
  1::bigint,
  'Viewer can read the project document'
);

select throws_ok(
  $$ insert into datasets (project_id, name, format, storage_path, dataset_type)
     values ('20000000-0000-0000-0000-0000000001aa', 'viewer.csv', 'csv',
             'organizations/10000000-0000-0000-0000-0000000001aa/projects/20000000-0000-0000-0000-0000000001aa/datasets/viewer.csv', 'csv') $$,
  null,
  null,
  'Viewer cannot insert a dataset row'
);

select throws_ok(
  $$ insert into ingestion_events (project_id, document_id, event_type, status)
     values ('20000000-0000-0000-0000-0000000001aa', '40000000-0000-0000-0000-0000000001aa', 'upload_completed', 'success') $$,
  null,
  null,
  'Viewer cannot insert an ingestion_event'
);

select throws_ok(
  $$ insert into storage.objects (bucket_id, name) values
     ('project-files', 'organizations/10000000-0000-0000-0000-0000000001aa/projects/20000000-0000-0000-0000-0000000001aa/documents/viewer-upload.pdf') $$,
  null,
  null,
  'Viewer cannot insert a storage object in their own project'
);

-- ===== 3. Editor can upload/register in own project, not cross-project =====

select test_as('00000000-0000-0000-0000-0000000001a2'); -- editor

select lives_ok(
  $$ insert into storage.objects (bucket_id, name) values
     ('project-files', 'organizations/10000000-0000-0000-0000-0000000001aa/projects/20000000-0000-0000-0000-0000000001aa/documents/editor-upload.pdf') $$,
  'Editor can insert a storage object in their own project'
);

select lives_ok(
  $$ insert into datasets (project_id, name, format, storage_path, dataset_type, file_name, sha256_hash)
     values ('20000000-0000-0000-0000-0000000001aa', 'editor.csv', 'csv',
             'organizations/10000000-0000-0000-0000-0000000001aa/projects/20000000-0000-0000-0000-0000000001aa/datasets/editor.csv',
             'csv', 'editor.csv', 'abc123') $$,
  'Editor can insert a dataset row with new provenance columns'
);

select lives_ok(
  $$ insert into ingestion_events (project_id, document_id, event_type, status, message)
     values ('20000000-0000-0000-0000-0000000001aa', '40000000-0000-0000-0000-0000000001aa', 'metadata_registered', 'success', 'editor logged event') $$,
  'Editor can insert an ingestion_event'
);

select throws_ok(
  $$ insert into storage.objects (bucket_id, name) values
     ('project-files', 'organizations/10000000-0000-0000-0000-0000000001bb/projects/20000000-0000-0000-0000-0000000001bb/documents/cross-project.pdf') $$,
  null,
  null,
  'Editor of Project A2 cannot insert a storage object into Project B2 path'
);

-- ===== 4. Complete outsider =====

select test_as('00000000-0000-0000-0000-0000000000c1');

select is(
  (select count(*) from ingestion_events where project_id = '20000000-0000-0000-0000-0000000001aa'),
  0::bigint,
  'Non-member sees zero ingestion_events'
);

select * from finish();
rollback;
