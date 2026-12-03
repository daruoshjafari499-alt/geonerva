-- 0003_rls_fixes.sql
-- Fixes an omission in 0001_init.sql: the `jurisdictions` table was created
-- without RLS enabled (caught by Supabase's security advisor after Sprint 1
-- hardening was applied to the real project).

alter table jurisdictions enable row level security;

-- jurisdictions is shared reference data (not tenant-scoped): any authenticated
-- user can read it (needed to pick a jurisdiction when creating a project), but
-- only the service role manages it — no insert/update/delete policy for
-- authenticated users is defined, which is intentional (platform master data).
create policy jurisdictions_select on jurisdictions
  for select
  to authenticated
  using (true);

-- Note: `spatial_ref_sys` (a PostGIS system table) also triggers the same
-- advisor warning on every Supabase+PostGIS project. It is owned by the
-- postgis extension, not by us, and altering it requires table-owner
-- privileges this migration role doesn't have. It holds only public SRID
-- reference data (no tenant data), so this is accepted as a known,
-- low-risk PostGIS default rather than something to work around.
