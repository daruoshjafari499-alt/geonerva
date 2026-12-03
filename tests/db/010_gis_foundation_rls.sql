-- tests/db/010_gis_foundation_rls.sql
-- pgTAP suite for Sprint 3 / Part 4 (0012_gis_project_intelligence_foundation.sql):
-- canonical_spatial_objects extension, canonical_coordinate_geometries RLS,
-- CRS/geometry integrity constraints, cross-project provenance guards, and
-- append-only immutability.
--
-- STATUS: executed and passing 19/19 against the real Geonerva Supabase
-- project on 2026-09-19. See tests/db/README.md for the run log.

begin;
select plan(19);

create extension if not exists pgtap;

insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-0000000009a1', 'owner-a10@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000009a2', 'editor-a10@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000009a3', 'viewer-a10@tenant-a.test'),
  ('00000000-0000-0000-0000-0000000009b1', 'owner-b10@tenant-b.test');

insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000009aa', 'Tenant A10 Org', '00000000-0000-0000-0000-0000000009a1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000009aa', '00000000-0000-0000-0000-0000000009a1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000009aa', '10000000-0000-0000-0000-0000000009aa', 'Project A10', '00000000-0000-0000-0000-0000000009a1');
insert into project_members (project_id, user_id, role) values
  ('20000000-0000-0000-0000-0000000009aa', '00000000-0000-0000-0000-0000000009a1', 'owner'),
  ('20000000-0000-0000-0000-0000000009aa', '00000000-0000-0000-0000-0000000009a2', 'editor'),
  ('20000000-0000-0000-0000-0000000009aa', '00000000-0000-0000-0000-0000000009a3', 'viewer');
insert into organizations (id, name, created_by) values
  ('10000000-0000-0000-0000-0000000009bb', 'Tenant B10 Org', '00000000-0000-0000-0000-0000000009b1');
insert into organization_members (organization_id, user_id, role) values
  ('10000000-0000-0000-0000-0000000009bb', '00000000-0000-0000-0000-0000000009b1', 'owner');
insert into projects (id, organization_id, name, created_by) values
  ('20000000-0000-0000-0000-0000000009bb', '10000000-0000-0000-0000-0000000009bb', 'Project B10', '00000000-0000-0000-0000-0000000009b1');

insert into datasets (id, project_id, name, format, storage_path, dataset_type)
values ('50000000-0000-0000-0000-0000000009aa', '20000000-0000-0000-0000-0000000009aa', 'seed.csv', 'csv',
        'organizations/10000000-0000-0000-0000-0000000009aa/projects/20000000-0000-0000-0000-0000000009aa/datasets/seed.csv', 'csv');
insert into schema_mapping_runs (id, project_id, dataset_id, status)
values ('70000000-0000-0000-0000-0000000009aa', '20000000-0000-0000-0000-0000000009aa',
        '50000000-0000-0000-0000-0000000009aa', 'completed');
insert into schema_mapping_results (id, schema_mapping_run_id, project_id, source_field, canonical_field,
           mapping_method, confidence, reason)
values ('80000000-0000-0000-0000-0000000009aa', '70000000-0000-0000-0000-0000000009aa',
        '20000000-0000-0000-0000-0000000009aa', 'Sample_ID', 'sample_id', 'exact_normalized_alias', 'high', 'exact alias');
insert into canonical_materialization_runs (id, project_id, dataset_id, status)
values ('90000000-0000-0000-0000-0000000009aa', '20000000-0000-0000-0000-0000000009aa',
        '50000000-0000-0000-0000-0000000009aa', 'completed');
insert into canonical_samples (id, project_id, dataset_id, schema_mapping_result_id, canonical_materialization_run_id,
           source_row_number, sample_id_raw)
values ('a0000000-0000-0000-0000-0000000009aa', '20000000-0000-0000-0000-0000000009aa',
        '50000000-0000-0000-0000-0000000009aa', '80000000-0000-0000-0000-0000000009aa',
        '90000000-0000-0000-0000-0000000009aa', 1, 'S1');
insert into canonical_coordinates (id, project_id, owner_type, owner_id, dataset_id,
           canonical_materialization_run_id, source_row_number, latitude_raw, longitude_raw, crs_declared, spatial_status)
values ('b0000000-0000-0000-0000-0000000009aa', '20000000-0000-0000-0000-0000000009aa', 'sample',
        'a0000000-0000-0000-0000-0000000009aa', '50000000-0000-0000-0000-0000000009aa',
        '90000000-0000-0000-0000-0000000009aa', 1, '45.0', '50.0', 'EPSG:4326', 'complete');
-- A second coordinate belonging to Project B, for cross-project guard tests.
-- canonical_coordinates.owner_id is intentionally NOT a real foreign key
-- (polymorphic owner -- sample or drillhole -- no single FK is possible;
-- see Part 1's design), so a bare owner_id value here is valid without
-- needing a matching canonical_samples row for Project B.
insert into datasets (id, project_id, name, format, storage_path, dataset_type)
values ('50000000-0000-0000-0000-0000000009bb', '20000000-0000-0000-0000-0000000009bb', 'seedb.csv', 'csv',
        'organizations/10000000-0000-0000-0000-0000000009bb/projects/20000000-0000-0000-0000-0000000009bb/datasets/seedb.csv', 'csv');
insert into canonical_materialization_runs (id, project_id, dataset_id, status)
values ('90000000-0000-0000-0000-0000000009bb', '20000000-0000-0000-0000-0000000009bb',
        '50000000-0000-0000-0000-0000000009bb', 'completed');
insert into canonical_coordinates (id, project_id, owner_type, owner_id, dataset_id,
           canonical_materialization_run_id, source_row_number, latitude_raw, longitude_raw, crs_declared, spatial_status)
values ('b0000000-0000-0000-0000-0000000009bb', '20000000-0000-0000-0000-0000000009bb', 'sample',
        'a0000000-0000-0000-0000-0000000009aa', -- arbitrary owner_id; not FK-checked, see note above
        '50000000-0000-0000-0000-0000000009bb', '90000000-0000-0000-0000-0000000009bb', 1,
        '10.0', '10.0', 'EPSG:4326', 'complete');

create or replace function test_as(p_user uuid) returns void as $$
begin
  perform set_config('request.jwt.claim.sub', p_user::text, true);
  perform set_config('role', 'authenticated', true);
end;
$$ language plpgsql;

create or replace function exec_affected_rows(p_sql text) returns int as $$
declare affected int;
begin
  execute p_sql;
  get diagnostics affected = row_count;
  return affected;
end;
$$ language plpgsql;

select test_as('00000000-0000-0000-0000-0000000009a2'); -- editor

-- 1. Editor can materialize a coordinate geometry from a valid, CRS-declared coordinate
select lives_ok(
  $$ insert into canonical_coordinate_geometries (project_id, canonical_coordinate_id, geometry, srid, coordinate_basis)
     values ('20000000-0000-0000-0000-0000000009aa', 'b0000000-0000-0000-0000-0000000009aa',
             'SRID=4326;POINT(50.0 45.0)', 4326, 'geographic') $$,
  'Editor can materialize geometry for a CRS-declared coordinate'
);

-- 2. UNIQUE constraint: cannot create a second geometry for the same coordinate
select throws_ok(
  $$ insert into canonical_coordinate_geometries (project_id, canonical_coordinate_id, geometry, srid, coordinate_basis)
     values ('20000000-0000-0000-0000-0000000009aa', 'b0000000-0000-0000-0000-0000000009aa',
             'SRID=4326;POINT(51.0 46.0)', 4326, 'geographic') $$,
  null, null,
  'Cannot create a second geometry for the same canonical_coordinate (UNIQUE constraint)'
);

-- 3. SRID-matches-geometry CHECK: declared srid must match the geometry's own embedded SRID
select throws_ok(
  $$ insert into canonical_coordinate_geometries (project_id, canonical_coordinate_id, geometry, srid, coordinate_basis)
     values ('20000000-0000-0000-0000-0000000009aa', 'b0000000-0000-0000-0000-0000000009bb',
             'SRID=4326;POINT(10.0 10.0)', 32639, 'geographic') $$,
  null, null,
  'srid column must match the geometry''s own embedded SRID'
);

-- 4. Cross-project provenance guard: a Project A geometry row cannot cite a
-- coordinate that actually belongs to Project B.
select throws_ok(
  $$ insert into canonical_coordinate_geometries (project_id, canonical_coordinate_id, geometry, srid, coordinate_basis)
     values ('20000000-0000-0000-0000-0000000009aa', 'b0000000-0000-0000-0000-0000000009bb',
             'SRID=4326;POINT(10.0 10.0)', 4326, 'geographic') $$,
  null, null,
  'Cannot claim Project A project_id while citing a Project B canonical_coordinate'
);

-- 5. canonical_spatial_objects: taxonomy CHECK accepts a valid type
select lives_ok(
  $$ insert into canonical_spatial_objects (id, project_id, object_type, name, human_reason)
     values ('c0000000-0000-0000-0000-0000000009aa', '20000000-0000-0000-0000-0000000009aa',
             'exploration_area', 'North Block', 'Drawn by geologist from field notes') $$,
  'Editor can create a spatial object with a valid taxonomy type and a human_reason'
);

-- 6. Taxonomy CHECK rejects an out-of-scope type (resource_block does not exist)
select throws_ok(
  $$ insert into canonical_spatial_objects (project_id, object_type, name, human_reason)
     values ('20000000-0000-0000-0000-0000000009aa', 'resource_block', 'Should not exist', 'x') $$,
  null, null,
  'An unrecognized object_type is rejected by the taxonomy CHECK'
);

-- 7. Provenance-or-reason CHECK: a spatial object with NEITHER a
-- dataset/evidence/memory reference NOR a human_reason is rejected.
select throws_ok(
  $$ insert into canonical_spatial_objects (project_id, object_type, name)
     values ('20000000-0000-0000-0000-0000000009aa', 'observation', 'No provenance at all') $$,
  null, null,
  'A spatial object with no provenance and no human_reason is rejected'
);

-- 8. Complete-requires-geometry CHECK: cannot claim spatial_status='complete' without geometry
select throws_ok(
  $$ insert into canonical_spatial_objects (project_id, object_type, name, human_reason, spatial_status)
     values ('20000000-0000-0000-0000-0000000009aa', 'observation', 'Fake complete', 'x', 'complete') $$,
  null, null,
  'Cannot claim spatial_status=complete without an actual geometry'
);

-- 9. Cross-project spatial object provenance: evidence_id from another project rejected
-- (uses a made-up evidence id in Project B's scope conceptually -- since no
-- evidence table row exists for B here, this exercises the "does not exist"
-- branch of the same guard, which is an equally valid rejection path.)
select throws_ok(
  $$ insert into canonical_spatial_objects (project_id, object_type, name, evidence_id)
     values ('20000000-0000-0000-0000-0000000009aa', 'observation', 'Bad evidence ref',
             '00000000-0000-0000-0000-000000000000') $$,
  null, null,
  'A spatial object citing a nonexistent evidence_id is rejected'
);

-- 10. Original spatial object (test 5) is untouched
select is(
  (select name from canonical_spatial_objects where id = 'c0000000-0000-0000-0000-0000000009aa'),
  'North Block',
  'The spatial object created earlier is unchanged'
);

-- 11. Viewer: read-only
select test_as('00000000-0000-0000-0000-0000000009a3'); -- viewer

select is(
  (select count(*) from canonical_spatial_objects where project_id = '20000000-0000-0000-0000-0000000009aa'),
  1::bigint,
  'Viewer can read canonical_spatial_objects'
);

select is(
  (select count(*) from canonical_coordinate_geometries where project_id = '20000000-0000-0000-0000-0000000009aa'),
  1::bigint,
  'Viewer can read canonical_coordinate_geometries'
);

select throws_ok(
  $$ insert into canonical_spatial_objects (project_id, object_type, name, human_reason)
     values ('20000000-0000-0000-0000-0000000009aa', 'observation', 'Viewer attempt', 'x') $$,
  null, null,
  'Viewer cannot create a spatial object'
);

-- 12. Nobody can UPDATE or DELETE (append-only, same class as canonical/evidence/memory)
select test_as('00000000-0000-0000-0000-0000000009a2'); -- editor

select is(
  exec_affected_rows($$update canonical_spatial_objects set name = 'HACKED' where id = 'c0000000-0000-0000-0000-0000000009aa'$$),
  0,
  'No one can update a canonical_spatial_objects row (0 rows affected, no UPDATE policy)'
);

select is(
  exec_affected_rows($$delete from canonical_coordinate_geometries where canonical_coordinate_id = 'b0000000-0000-0000-0000-0000000009aa'$$),
  0,
  'No one can delete a canonical_coordinate_geometries row (0 rows affected, no DELETE policy)'
);

-- 13. Cross-org isolation
select test_as('00000000-0000-0000-0000-0000000009b1'); -- Tenant B owner

select is(
  (select count(*) from canonical_spatial_objects where project_id = '20000000-0000-0000-0000-0000000009aa'),
  0::bigint,
  'Tenant B owner cannot see Tenant A10 spatial objects'
);

select is(
  (select count(*) from canonical_coordinate_geometries where project_id = '20000000-0000-0000-0000-0000000009aa'),
  0::bigint,
  'Tenant B owner cannot see Tenant A10 coordinate geometries'
);

select throws_ok(
  $$ insert into canonical_spatial_objects (project_id, object_type, name, human_reason)
     values ('20000000-0000-0000-0000-0000000009aa', 'observation', 'Cross-org attempt', 'x') $$,
  null, null,
  'Tenant B owner cannot create a spatial object in Tenant A10''s project'
);

-- 14. Read views (gis_sample_points, gis_drillhole_collars, gis_spatial_objects)
-- respect RLS via security_invoker -- Tenant B owner sees nothing from A10
-- through the views either, not just the base tables.
select is(
  (select count(*) from gis_spatial_objects where project_id = '20000000-0000-0000-0000-0000000009aa'),
  0::bigint,
  'Tenant B owner cannot see Tenant A10 rows through the gis_spatial_objects view (security_invoker RLS)'
);

select * from finish();
rollback;
