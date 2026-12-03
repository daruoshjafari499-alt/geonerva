-- 0012_gis_project_intelligence_foundation.sql
-- Sprint 3 / Part 4 -- GIS Project Intelligence Foundation.
--
-- Extends (does not recreate) canonical_spatial_objects, which was created
-- empty/reserved in 0009 specifically for this Part. Adds one new table,
-- canonical_coordinate_geometries, which materializes canonical_coordinates
-- (Part 1) into real PostGIS geometry -- but ONLY when a source CRS was
-- explicitly declared and unambiguously parses to a known EPSG code. No
-- guessing, ever -- see app/gis/crs.py and ADR-0019.
--
-- Deliberately NOT built here (see ADR-0019): a drillhole trace/LineString
-- table. No survey/deviation data is captured anywhere in the pipeline yet
-- (Sprint 3 Parts 1-3 never ingested it), so a trace table would sit
-- permanently empty -- unused schema is exactly the unnecessary
-- abstraction the directive warns against. Collar points (via
-- canonical_coordinate_geometries, owner_type='drillhole') are the whole of
-- drillhole GIS support in this Part.

-- ===== Extend canonical_spatial_objects (created empty in 0009) =====

alter table canonical_spatial_objects
  drop constraint canonical_spatial_objects_object_type_check;

alter table canonical_spatial_objects
  add constraint canonical_spatial_objects_object_type_check check (object_type in (
    'exploration_area', 'license_boundary', 'permit_boundary', 'geological_unit',
    'geological_contact', 'fault', 'fracture', 'alteration_zone', 'mineralized_zone',
    'sample_location', 'drillhole_collar', 'infrastructure', 'road', 'drainage',
    'target_area', 'observation', 'project_boundary', 'tenement', 'other'
  ));
-- Taxonomy is a plain CHECK enum, same choice as every other taxonomy in
-- this project (evidence_type, censoring_type, ...) -- extensible later by
-- a small forward ALTER, never by silently accepting arbitrary text.

alter table canonical_spatial_objects add column geometry geometry;
alter table canonical_spatial_objects add column geometry_type text
  check (geometry_type in ('Point', 'LineString', 'Polygon', 'MultiPoint', 'MultiLineString', 'MultiPolygon'));
alter table canonical_spatial_objects add column srid int;
alter table canonical_spatial_objects add column spatial_status text not null default 'crs_missing'
  check (spatial_status in ('complete', 'crs_missing', 'ambiguous', 'invalid'));
alter table canonical_spatial_objects add column evidence_id uuid references evidence(id) on delete restrict;
alter table canonical_spatial_objects add column memory_entry_id uuid references project_memory_entries(id) on delete restrict;
alter table canonical_spatial_objects add column created_by uuid references auth.users(id) default auth.uid();
-- Required when an object has no other provenance at all (not derived from
-- a dataset/materialization run/evidence/memory entry) -- directive §15:
-- "هیچ spatial object مهمی نباید بدون provenance معتبر ایجاد شود، مگر
-- اینکه explicitly human-created باشد و actor/time/reason داشته باشد."
-- created_by (actor) + created_at (time, already existed) are already
-- columns; human_reason is the remaining piece.
alter table canonical_spatial_objects add column human_reason text;

alter table canonical_spatial_objects add constraint canonical_spatial_objects_provenance_or_reason check (
  num_nonnulls(dataset_id, canonical_materialization_run_id, evidence_id, memory_entry_id) > 0
  or human_reason is not null
);

-- A row claiming spatial_status='complete' must actually carry a geometry,
-- a geometry_type, and an explicit SRID together -- never a partial claim.
alter table canonical_spatial_objects add constraint canonical_spatial_objects_complete_requires_geometry check (
  spatial_status <> 'complete' or (geometry is not null and geometry_type is not null and srid is not null)
);

create index idx_canonical_spatial_objects_geometry on canonical_spatial_objects using gist (geometry) where geometry is not null;
create index idx_canonical_spatial_objects_type on canonical_spatial_objects(object_type);
create index idx_canonical_spatial_objects_evidence on canonical_spatial_objects(evidence_id) where evidence_id is not null;
create index idx_canonical_spatial_objects_memory on canonical_spatial_objects(memory_entry_id) where memory_entry_id is not null;

-- Provenance-consistency guard for the two new reference columns, same
-- pattern as every other cross-project citation guard in this schema
-- (app.validate_memory_provenance_link, app.validate_evidence_provenance_link, ...).

create or replace function app.validate_spatial_object_provenance()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  target_project_id uuid;
begin
  if new.evidence_id is not null then
    select project_id into target_project_id from evidence where id = new.evidence_id;
    if target_project_id is null or target_project_id is distinct from new.project_id then
      raise exception 'project_id does not match the project_id of the referenced evidence row';
    end if;
  end if;

  if new.memory_entry_id is not null then
    select project_id into target_project_id from project_memory_entries where id = new.memory_entry_id;
    if target_project_id is null or target_project_id is distinct from new.project_id then
      raise exception 'project_id does not match the project_id of the referenced project_memory_entry';
    end if;
  end if;

  return new;
end;
$$;

create trigger canonical_spatial_objects_validate_provenance
  before insert on canonical_spatial_objects
  for each row execute function app.validate_spatial_object_provenance();

-- ===== Canonical Coordinate Geometries =====
-- Materializes canonical_coordinates (Part 1) into real PostGIS geometry.
-- A separate, additive table -- canonical_coordinates itself (already live
-- since Part 1) is never altered or mutated; this is a derived spatial
-- representation, created only when spatialization is safe.

create table canonical_coordinate_geometries (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  canonical_coordinate_id uuid not null unique references canonical_coordinates(id) on delete restrict,
  geometry geometry(Point) not null,
  srid int not null,
  -- Which raw fields the point was built from -- geographic (lat/lon) and
  -- projected (easting/northing) are never combined into the same point
  -- (directive §4: "هرگز این دو را با هم ترکیب نکن").
  coordinate_basis text not null check (coordinate_basis in ('geographic', 'projected')),
  created_at timestamptz not null default now(),
  constraint canonical_coordinate_geometries_srid_matches check (srid = ST_SRID(geometry))
);

create index idx_coordinate_geometries_project on canonical_coordinate_geometries(project_id);
create index idx_coordinate_geometries_geom on canonical_coordinate_geometries using gist (geometry);

alter table canonical_coordinate_geometries enable row level security;

create policy coordinate_geometries_select on canonical_coordinate_geometries
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy coordinate_geometries_insert on canonical_coordinate_geometries
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));
-- No UPDATE, no DELETE: same append-only/immutable class as every derived
-- canonical/evidence/memory table in this schema. Re-spatializing after a
-- CRS is corrected means deleting is never needed either -- a coordinate
-- row that was crs_missing simply never got a geometry row; once corrected
-- (a NEW canonical_coordinates row, since Part 1's canonical data is
-- immutable too), a NEW canonical_coordinate_geometries row is created for
-- that new coordinate. The UNIQUE constraint on canonical_coordinate_id
-- prevents two geometries ever being claimed for the same coordinate row.

create or replace function app.validate_coordinate_geometry_provenance()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  target_project_id uuid;
begin
  select project_id into target_project_id from canonical_coordinates where id = new.canonical_coordinate_id;
  if target_project_id is null or target_project_id is distinct from new.project_id then
    raise exception 'project_id does not match the project_id of the referenced canonical_coordinate';
  end if;
  return new;
end;
$$;

create trigger coordinate_geometries_validate_provenance
  before insert on canonical_coordinate_geometries
  for each row execute function app.validate_coordinate_geometry_provenance();

-- ===== Read views for Sample / Drillhole collar GIS (directive §5, §6) =====
-- `security_invoker = true` (supported since PG15, this project runs PG17)
-- makes each view evaluate RLS as the QUERYING role, not the view's owner
-- -- without this, a view created by a privileged role could silently
-- bypass RLS entirely. No RLS policy is defined on the views themselves;
-- security_invoker delegates entirely to the underlying tables' own RLS
-- (canonical_samples/canonical_drillholes/canonical_coordinates/
-- canonical_coordinate_geometries), which is already tested and correct.
-- ST_AsGeoJSON converts geometry to GeoJSON server-side, since PostgREST
-- does not serialize PostGIS `geometry` columns to GeoJSON on its own.

create view gis_sample_points with (security_invoker = true) as
select
  cs.id as canonical_sample_id,
  cs.project_id,
  cs.sample_id_raw,
  cs.dataset_id,
  cs.schema_mapping_result_id,
  ccg.id as geometry_id,
  ccg.srid,
  ccg.coordinate_basis,
  ST_AsGeoJSON(ccg.geometry)::jsonb as geometry_geojson
from canonical_samples cs
join canonical_coordinates cc on cc.owner_type = 'sample' and cc.owner_id = cs.id
join canonical_coordinate_geometries ccg on ccg.canonical_coordinate_id = cc.id;

create view gis_drillhole_collars with (security_invoker = true) as
select
  cdh.id as canonical_drillhole_id,
  cdh.project_id,
  cdh.hole_id_raw,
  cdh.dataset_id,
  cdh.schema_mapping_result_id,
  ccg.id as geometry_id,
  ccg.srid,
  ccg.coordinate_basis,
  ST_AsGeoJSON(ccg.geometry)::jsonb as geometry_geojson
from canonical_drillholes cdh
join canonical_coordinates cc on cc.owner_type = 'drillhole' and cc.owner_id = cdh.id
join canonical_coordinate_geometries ccg on ccg.canonical_coordinate_id = cc.id;

-- Same pattern for spatial objects -- a GeoJSON-ready read view, since
-- PostgREST can't serialize the `geometry` column directly either.

create view gis_spatial_objects with (security_invoker = true) as
select
  id as spatial_object_id,
  project_id,
  object_type,
  name,
  spatial_status,
  srid,
  geometry_type,
  dataset_id,
  evidence_id,
  memory_entry_id,
  human_reason,
  case when geometry is not null then ST_AsGeoJSON(geometry)::jsonb else null end as geometry_geojson
from canonical_spatial_objects;
