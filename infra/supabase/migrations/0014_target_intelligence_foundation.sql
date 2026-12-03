-- 0014_target_intelligence_foundation.sql
-- Sprint 4 / Part 2 -- Target Intelligence foundation.
--
-- STATUS: DRAFT. Not applied to any database. Depends on 0001-0013 being
-- applied first (0013 itself is not applied or DB-tested yet).
-- Design: docs/adr/0021-target-intelligence-and-prospectivity-separation.md
-- (status PROPOSED). Open decisions D2-D6 are resolved here with
-- conservative DEFAULTS, listed at the end of this file; they need human
-- approval before this migration is applied anywhere.
--
-- What this migration is NOT: no fusion/maturity tables (those are
-- deterministic on-demand projections in Python), no prospectivity
-- tables, no scores, no cost/economic columns, no resource/reserve
-- concepts. Absence of data is represented by NULL / absence of rows,
-- never by a value that could be read as a negative finding.

-- ===== exploration_targets: immutable identity =====
-- FK convention in this file: references to history (target_id,
-- supersedes_*, evidence_id, spatial_object_id) use the default NO ACTION
-- (checked at end of statement): a direct DELETE of a referenced row is
-- blocked, while deleting a whole project (ON DELETE CASCADE on
-- project_id) can still remove every dependent row in one statement.

create table exploration_targets (
  id uuid primary key default gen_random_uuid(),
  project_id uuid not null references projects(id) on delete cascade,
  target_level text not null check (target_level in ('zone', 'target')),
  -- Only human/imported origins exist today. 'prospectivity_run' is added
  -- by a later forward ALTER once the engine and its run table exist.
  origin_type text not null check (origin_type in ('human_defined', 'imported')),
  created_by uuid references auth.users(id) default auth.uid(),
  created_at timestamptz not null default now()
);
create index idx_exploration_targets_project on exploration_targets(project_id);

-- ===== exploration_target_versions: versioned descriptive content =====
-- Same linear-lineage pattern as 0010/0011/0013, INCLUDING the
-- root-version CHECK (the trigger returns early when there is no
-- predecessor, so that invariant must live in a CHECK).

create table exploration_target_versions (
  id uuid primary key default gen_random_uuid(),
  project_id uuid not null references projects(id) on delete cascade,
  target_id uuid not null references exploration_targets(id),
  version int not null default 1,
  supersedes_version_id uuid references exploration_target_versions(id),
  name text not null,
  -- Human-entered descriptive text; deliberately NOT an enum (the
  -- vocabulary is scientific policy, ADR-0021 D3).
  target_type text,
  geological_context text,
  commodity_interest text[],
  -- Geometry is NOT duplicated: it lives in canonical_spatial_objects.
  -- NULL means "geometry not defined yet", never "no geometry exists".
  spatial_object_id uuid references canonical_spatial_objects(id),
  -- NULL means "positional uncertainty not established" (default D4: kept
  -- on the version, not on live canonical_spatial_objects). A stated value
  -- must be > 0 and must come with its basis.
  positional_uncertainty_m numeric,
  positional_uncertainty_basis text,
  reason text,
  created_by uuid references auth.users(id) default auth.uid(),
  created_at timestamptz not null default now(),
  constraint exploration_target_versions_version_positive check (version >= 1),
  constraint exploration_target_versions_no_self_supersede check (supersedes_version_id is null or supersedes_version_id <> id),
  constraint exploration_target_versions_one_successor unique (supersedes_version_id),
  constraint exploration_target_versions_initial_version_is_one check (supersedes_version_id is not null or version = 1),
  constraint exploration_target_versions_unique_per_target unique (target_id, version),
  constraint exploration_target_versions_name_not_blank check (btrim(name) <> ''),
  constraint exploration_target_versions_uncertainty_positive check (positional_uncertainty_m is null or positional_uncertainty_m > 0),
  constraint exploration_target_versions_uncertainty_has_basis check (
    positional_uncertainty_m is null
    or (positional_uncertainty_basis is not null and btrim(positional_uncertainty_basis) <> '')
  )
);
create index idx_target_versions_project on exploration_target_versions(project_id);
create index idx_target_versions_target on exploration_target_versions(target_id);
create index idx_target_versions_spatial on exploration_target_versions(spatial_object_id) where spatial_object_id is not null;

-- ===== target_lifecycle_events: human process decisions (event log) =====
-- Lifecycle is a PROCESS state decided by people. It is not a scientific
-- finding, and no state means "confirmed deposit".

create table target_lifecycle_events (
  id uuid primary key default gen_random_uuid(),
  project_id uuid not null references projects(id) on delete cascade,
  target_id uuid not null references exploration_targets(id),
  seq int not null,
  from_state text,
  to_state text not null,
  reason text not null,
  created_by uuid references auth.users(id) default auth.uid(),
  created_at timestamptz not null default now(),
  constraint target_lifecycle_events_states check (
    to_state in ('candidate', 'under_review', 'prioritized', 'deferred', 'rejected', 'withdrawn')
    and (from_state is null or from_state in ('candidate', 'under_review', 'prioritized', 'deferred', 'rejected', 'withdrawn'))
  ),
  constraint target_lifecycle_events_seq_positive check (seq >= 1),
  constraint target_lifecycle_events_unique_seq unique (target_id, seq),
  constraint target_lifecycle_events_first_event check (
    (seq = 1 and from_state is null and to_state = 'candidate')
    or (seq > 1 and from_state is not null)
  ),
  constraint target_lifecycle_events_reason_not_blank check (btrim(reason) <> '')
);
create index idx_target_lifecycle_project on target_lifecycle_events(project_id);

-- ===== target_evidence_links: stance lives on the ASSOCIATION =====
-- The same evidence row can support one target and be neutral for another,
-- so stance is never a property of evidence itself (no duplication of
-- evidence). "No link" means UNASSESSED -- it is NOT "neutral".

create table target_evidence_links (
  id uuid primary key default gen_random_uuid(),
  project_id uuid not null references projects(id) on delete cascade,
  target_id uuid not null references exploration_targets(id),
  evidence_id uuid not null references evidence(id),
  evidence_domain text not null check (evidence_domain in (
    'geological_mapping', 'lithology_stratigraphy', 'structural_geology', 'geochemistry',
    'geophysics', 'drilling', 'field_observation', 'remote_sensing', 'known_occurrence',
    'external_analysis', 'other'
  )),
  stance text not null check (stance in ('supports', 'contradicts', 'neutral')),
  stance_reason text not null,
  version int not null default 1,
  supersedes_link_id uuid references target_evidence_links(id),
  created_by uuid references auth.users(id) default auth.uid(),
  created_at timestamptz not null default now(),
  constraint target_evidence_links_version_positive check (version >= 1),
  constraint target_evidence_links_no_self_supersede check (supersedes_link_id is null or supersedes_link_id <> id),
  constraint target_evidence_links_one_successor unique (supersedes_link_id),
  constraint target_evidence_links_initial_version_is_one check (supersedes_link_id is not null or version = 1),
  constraint target_evidence_links_reason_not_blank check (btrim(stance_reason) <> '')
);
-- Exactly one chain per (target, evidence) pair: two independent root links
-- would let a contradictory stance hide next to a supportive one.
create unique index uq_target_evidence_root_link on target_evidence_links(target_id, evidence_id) where supersedes_link_id is null;
create index idx_target_links_project on target_evidence_links(project_id);
create index idx_target_links_target on target_evidence_links(target_id);
create index idx_target_links_evidence on target_evidence_links(evidence_id);

-- ===== RLS: same pattern as every table since 0010 =====
-- select: project members and org owner/admin; insert: project owner/editor
-- and org owner/admin; NO update, NO delete for anyone.

alter table exploration_targets enable row level security;
alter table exploration_target_versions enable row level security;
alter table target_lifecycle_events enable row level security;
alter table target_evidence_links enable row level security;

create policy exploration_targets_select on exploration_targets
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy exploration_targets_insert on exploration_targets
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy target_versions_select on exploration_target_versions
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy target_versions_insert on exploration_target_versions
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy target_lifecycle_select on target_lifecycle_events
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy target_lifecycle_insert on target_lifecycle_events
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy target_links_select on target_evidence_links
  for select using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));
create policy target_links_insert on target_evidence_links
  for insert with check (app.current_project_role(project_id) in ('owner', 'editor') or app.current_project_org_role(project_id) in ('owner', 'admin'));

-- ===== Integrity triggers (cross-project guards RLS cannot express) =====
-- SECURITY DEFINER so the checks can read rows the caller may not see;
-- they only ever RAISE, never write.

create or replace function app.validate_exploration_target_version()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  t_project uuid;
  prev record;
  so_project uuid;
  so_type text;
begin
  select project_id into t_project from exploration_targets where id = new.target_id;
  if t_project is null then
    raise exception 'target % does not exist', new.target_id;
  end if;
  if t_project is distinct from new.project_id then
    raise exception 'project_id does not match the project of the referenced target';
  end if;

  if new.supersedes_version_id is not null then
    select target_id, version into prev from exploration_target_versions where id = new.supersedes_version_id;
    if not found then
      raise exception 'supersedes_version_id % does not exist', new.supersedes_version_id;
    end if;
    if prev.target_id is distinct from new.target_id then
      raise exception 'Cannot supersede a version belonging to a different target';
    end if;
    if new.version is distinct from prev.version + 1 then
      raise exception 'version must be exactly one greater than the version it supersedes (expected %, got %)', prev.version + 1, new.version;
    end if;
  end if;

  if new.spatial_object_id is not null then
    select project_id, object_type into so_project, so_type from canonical_spatial_objects where id = new.spatial_object_id;
    if so_project is null then
      raise exception 'spatial_object_id % does not exist', new.spatial_object_id;
    end if;
    if so_project is distinct from new.project_id then
      raise exception 'spatial_object_id must belong to the same project as the target version';
    end if;
    if so_type is distinct from 'target_area' then
      raise exception 'spatial_object_id must reference a spatial object of type target_area (got %)', so_type;
    end if;
  end if;

  return new;
end;
$$;

create trigger exploration_target_versions_validate
  before insert on exploration_target_versions
  for each row execute function app.validate_exploration_target_version();

create or replace function app.validate_target_lifecycle_event()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  t_project uuid;
  prev_to text;
  allowed boolean;
begin
  select project_id into t_project from exploration_targets where id = new.target_id;
  if t_project is null then
    raise exception 'target % does not exist', new.target_id;
  end if;
  if t_project is distinct from new.project_id then
    raise exception 'project_id does not match the project of the referenced target';
  end if;

  if new.seq = 1 then
    return new;  -- the CHECK constraint already enforces from_state NULL and to_state 'candidate'
  end if;

  select to_state into prev_to from target_lifecycle_events where target_id = new.target_id and seq = new.seq - 1;
  if prev_to is null then
    raise exception 'lifecycle event seq % has no preceding event', new.seq;
  end if;
  if new.from_state is distinct from prev_to then
    raise exception 'from_state (%) does not match the current lifecycle state (%)', new.from_state, prev_to;
  end if;

  -- Allowed transitions (mirrored in app/target_intelligence/lifecycle.py;
  -- a unit test compares the two so they cannot drift silently).
  allowed := case prev_to
    when 'candidate'    then new.to_state in ('under_review', 'deferred', 'rejected', 'withdrawn')
    when 'under_review' then new.to_state in ('prioritized', 'deferred', 'rejected', 'withdrawn')
    when 'prioritized'  then new.to_state in ('under_review', 'deferred', 'rejected', 'withdrawn')
    when 'deferred'     then new.to_state in ('under_review', 'rejected', 'withdrawn')
    when 'rejected'     then new.to_state in ('under_review')
    else false
  end;
  if not allowed then
    raise exception 'lifecycle transition % -> % is not allowed', prev_to, new.to_state;
  end if;

  return new;
end;
$$;

create trigger target_lifecycle_events_validate
  before insert on target_lifecycle_events
  for each row execute function app.validate_target_lifecycle_event();

create or replace function app.validate_target_evidence_link()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  t_project uuid;
  e_project uuid;
  prev record;
begin
  select project_id into t_project from exploration_targets where id = new.target_id;
  if t_project is null then
    raise exception 'target % does not exist', new.target_id;
  end if;
  if t_project is distinct from new.project_id then
    raise exception 'project_id does not match the project of the referenced target';
  end if;

  select project_id into e_project from evidence where id = new.evidence_id;
  if e_project is null then
    raise exception 'evidence % does not exist', new.evidence_id;
  end if;
  if e_project is distinct from new.project_id then
    raise exception 'project_id does not match the project of the referenced evidence';
  end if;

  if new.supersedes_link_id is not null then
    select target_id, evidence_id, version into prev from target_evidence_links where id = new.supersedes_link_id;
    if not found then
      raise exception 'supersedes_link_id % does not exist', new.supersedes_link_id;
    end if;
    if prev.target_id is distinct from new.target_id or prev.evidence_id is distinct from new.evidence_id then
      raise exception 'A superseding link must concern the same target and the same evidence as the link it supersedes';
    end if;
    if new.version is distinct from prev.version + 1 then
      raise exception 'version must be exactly one greater than the link it supersedes (expected %, got %)', prev.version + 1, new.version;
    end if;
  end if;

  return new;
end;
$$;

create trigger target_evidence_links_validate
  before insert on target_evidence_links
  for each row execute function app.validate_target_evidence_link();

-- ===== Read views (security_invoker: the caller's RLS applies) =====

create view target_current_state with (security_invoker = true) as
select
  t.id as target_id,
  t.project_id,
  t.target_level,
  t.origin_type,
  t.created_at as target_created_at,
  v.id as version_id,
  v.version,
  v.name,
  v.target_type,
  v.geological_context,
  v.commodity_interest,
  v.spatial_object_id,
  v.positional_uncertainty_m,
  v.positional_uncertainty_basis,
  v.created_at as version_created_at,
  e.to_state as lifecycle_state,
  e.seq as lifecycle_seq,
  e.created_at as lifecycle_changed_at
from exploration_targets t
left join lateral (
  select ver.id, ver.version, ver.name, ver.target_type, ver.geological_context, ver.commodity_interest,
         ver.spatial_object_id, ver.positional_uncertainty_m, ver.positional_uncertainty_basis, ver.created_at
  from exploration_target_versions ver
  where ver.target_id = t.id
    and not exists (select 1 from exploration_target_versions s where s.supersedes_version_id = ver.id)
  limit 1
) v on true
left join lateral (
  select ev.to_state, ev.seq, ev.created_at
  from target_lifecycle_events ev
  where ev.target_id = t.id
  order by ev.seq desc
  limit 1
) e on true;

-- Current (head-of-chain) link per (target, evidence) pair. Superseded
-- links stay in target_evidence_links; this view only hides them from
-- "current" readers, it deletes nothing.
create view target_evidence_current_links with (security_invoker = true) as
select
  l.id as link_id,
  l.project_id,
  l.target_id,
  l.evidence_id,
  l.evidence_domain,
  l.stance,
  l.stance_reason,
  l.version,
  l.supersedes_link_id,
  l.created_by,
  l.created_at
from target_evidence_links l
where not exists (select 1 from target_evidence_links s where s.supersedes_link_id = l.id);

-- ===== Atomic creation (RPC) =====
-- PostgREST runs each request in its own transaction, so a client cannot
-- insert a target, its first version and its first lifecycle event
-- atomically with three REST calls. This function does it in ONE
-- transaction. SECURITY INVOKER: every INSERT is still checked by the
-- caller's RLS policies and the triggers above.

create or replace function public.create_exploration_target(
  p_project_id uuid,
  p_target_level text,
  p_origin_type text,
  p_name text,
  p_target_type text default null,
  p_geological_context text default null,
  p_commodity_interest text[] default null,
  p_spatial_object_id uuid default null,
  p_positional_uncertainty_m numeric default null,
  p_positional_uncertainty_basis text default null,
  p_reason text default null
) returns uuid
language plpgsql
security invoker
set search_path = public
as $$
declare
  v_target_id uuid := gen_random_uuid();
begin
  insert into exploration_targets (id, project_id, target_level, origin_type)
  values (v_target_id, p_project_id, p_target_level, p_origin_type);

  insert into exploration_target_versions (
    project_id, target_id, version, name, target_type, geological_context, commodity_interest,
    spatial_object_id, positional_uncertainty_m, positional_uncertainty_basis, reason
  ) values (
    p_project_id, v_target_id, 1, p_name, p_target_type, p_geological_context, p_commodity_interest,
    p_spatial_object_id, p_positional_uncertainty_m, p_positional_uncertainty_basis, p_reason
  );

  insert into target_lifecycle_events (project_id, target_id, seq, from_state, to_state, reason)
  values (p_project_id, v_target_id, 1, null, 'candidate', coalesce(nullif(btrim(p_reason), ''), 'Target created'));

  return v_target_id;
end;
$$;

revoke all on function public.create_exploration_target(uuid, text, text, text, text, text, text[], uuid, numeric, text, text) from public, anon;
grant execute on function public.create_exploration_target(uuid, text, text, text, text, text, text[], uuid, numeric, text, text) to authenticated;

-- ===== Defaults chosen for the open decisions (NEED HUMAN APPROVAL) =====
-- D2: no endpoint/ingestion to create spatial objects in this step; a
--     target's geometry stays NULL ("not defined") until one exists.
-- D3: evidence_domain, lifecycle states and target_level vocabularies above
--     are PROVISIONAL (extend later with a forward ALTER, as 0012 did).
--     target_type / geological_context / commodity_interest are free text.
-- D4: positional uncertainty is stored on the target version, not on live
--     canonical_spatial_objects.
-- D5/D6: no sufficiency or duplicate-similarity thresholds exist in the
--     database; any such rule lives in versioned Python and is flagged
--     provisional until a geologist approves it.
