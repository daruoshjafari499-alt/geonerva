-- 0013_project_scientific_profile.sql
-- Sprint 4 / Part 1 -- Project Scientific Profile & Scientific Context Foundation.
--
-- Deliberately minimal-additive (see ADR-0020): the "known/unknown/uncertain/
-- conflicting" scientific-context model is NOT a new stored table here --
-- evidence, evidence_conflicts, and uncertainty_assessments (Sprint 3 Part 3)
-- already ARE that model. Classification is a deterministic Python
-- computation (app/scientific_profile/knowledge.py) over the existing rows.
--
-- The only genuinely new stored concept is project_scientific_profiles.
-- project_data_inventory is a VIEW (not a table), same reasoning as the
-- Part 4 gis_* views: a stored, cached count would go stale the moment new
-- data is ingested; a view recomputes it live.

create table project_scientific_profiles (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  version int not null default 1,
  status text not null default 'active' check (status in ('active', 'superseded')),
  supersedes_profile_id uuid references project_scientific_profiles(id) on delete restrict,
  project_type text,
  commodity_context text,
  description text,
  reason text,
  created_by uuid references auth.users(id) default auth.uid(),
  created_at timestamptz not null default now(),
  constraint project_scientific_profiles_version_positive check (version >= 1),
  constraint project_scientific_profiles_no_self_supersede check (supersedes_profile_id is null or supersedes_profile_id <> id),
  constraint project_scientific_profiles_one_successor unique (supersedes_profile_id),
  -- Fixed defect (Final Repair review): app.validate_scientific_profile_supersedes
  -- below returns early when supersedes_profile_id IS NULL, skipping its
  -- version-arithmetic check entirely -- without this CHECK, an initial
  -- (root) profile could be inserted with an arbitrary version (e.g. 99)
  -- instead of the intended 1. A root profile has no predecessor to
  -- validate against, so this invariant must live in a CHECK constraint,
  -- not the trigger. The identical gap exists in the already-LIVE
  -- app.validate_memory_entry_supersedes (0010) and
  -- app.validate_evidence_supersedes (0011) -- deliberately NOT touched
  -- here (out of this task's scope; those are live migrations and need
  -- their own explicit, separately-approved hardening pass).
  constraint project_scientific_profiles_initial_version_is_one check (supersedes_profile_id is not null or version = 1)
);

create index idx_scientific_profiles_project on project_scientific_profiles(project_id);
create index idx_scientific_profiles_supersedes on project_scientific_profiles(supersedes_profile_id);

alter table project_scientific_profiles enable row level security;

create policy scientific_profiles_select on project_scientific_profiles
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy scientific_profiles_insert on project_scientific_profiles
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create or replace function app.validate_scientific_profile_supersedes()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  prev_project_id uuid;
  prev_version int;
begin
  if new.supersedes_profile_id is null then
    return new;
  end if;

  select project_id, version into prev_project_id, prev_version
  from project_scientific_profiles where id = new.supersedes_profile_id;

  if prev_project_id is null then
    raise exception 'supersedes_profile_id % does not exist', new.supersedes_profile_id;
  end if;
  if prev_project_id is distinct from new.project_id then
    raise exception 'Cannot supersede a project_scientific_profiles row belonging to a different project';
  end if;
  if new.version is distinct from prev_version + 1 then
    raise exception 'version must be exactly one greater than the profile it supersedes (expected %, got %)', prev_version + 1, new.version;
  end if;

  return new;
end;
$$;

create trigger scientific_profiles_validate_supersedes
  before insert on project_scientific_profiles
  for each row execute function app.validate_scientific_profile_supersedes();

create view project_data_inventory with (security_invoker = true) as
select
  p.id as project_id,
  (select count(*) from documents d where d.project_id = p.id) as document_count,
  (select count(*) from datasets ds where ds.project_id = p.id) as dataset_count,
  (select count(*) from canonical_samples cs where cs.project_id = p.id) as sample_count,
  (select count(*) from canonical_assay_results car where car.project_id = p.id) as assay_result_count,
  (select count(*) from canonical_coordinates cc where cc.project_id = p.id) as coordinate_count,
  (select count(*) from canonical_coordinate_geometries ccg where ccg.project_id = p.id) as spatialized_coordinate_count,
  (select count(*) from canonical_drillholes cdh where cdh.project_id = p.id) as drillhole_count,
  (select count(*) from canonical_drillhole_intervals cdi where cdi.project_id = p.id) as drillhole_interval_count,
  (select count(*) from canonical_spatial_objects cso where cso.project_id = p.id) as spatial_object_count,
  (select count(*) from evidence e where e.project_id = p.id) as evidence_count,
  (select count(*) from evidence_conflicts ec where ec.project_id = p.id) as evidence_conflict_count,
  (select count(*) from project_memory_entries pme where pme.project_id = p.id) as memory_entry_count,
  (select count(*) from uncertainty_assessments ua where ua.project_id = p.id) as uncertainty_assessment_count
from projects p;
