-- GeoNerva Sprint 5 Part 2 / Project Management
-- STATUS: DRAFT / NOT FOR EXECUTION
-- This file is documentation only. Do not apply to any Supabase environment.
-- No Supabase schema or data is changed by this file.

-- Existing projects, project_members, organizations and jurisdictions are reused.
-- The API calls these functions only after a future reviewed migration is installed.
-- Both functions must execute with caller JWT context and must never use service role.

-- Required future contract (illustrative; review names, grants and policies first):
-- create_project(p_organization_id uuid, p_name text, p_description text,
--                p_stage text, p_jurisdiction_id uuid)
--   returns projects
--   security invoker
--   validates organization membership and role (owner/admin), inserts projects
--   with created_by = auth.uid(), then inserts project_members(owner, auth.uid())
--   atomically; rejects cross-tenant organization/jurisdiction references.

-- update_project(p_project_id uuid, p_name text, p_description text,
--                p_stage text, p_jurisdiction_id uuid)
--   returns projects
--   security invoker
--   validates project membership role (owner/editor), updates only the existing
--   project fields, preserves created_by/organization_id, and returns no row when
--   the project is not visible under RLS.

-- Required review before execution:
-- 1. project INSERT/UPDATE policies for owner/editor semantics.
-- 2. RPC grants to authenticated only; no anon/service-role shortcut.
-- 3. ownership and organization membership checks under auth.uid().
-- 4. transaction rollback behavior for project + project_members creation.
-- 5. pgTAP, RLS/JWT, cross-project and concurrency tests.
