-- 0015_target_intelligence_concurrency.sql
-- Sprint 4 closure: serialize append-only target operations per target.
-- STATUS: PREPARED, NOT APPLIED. Depends on 0014.
--
-- Each function locks the immutable target identity row before reading the
-- current head and inserting the next record. This makes the read/compute/
-- insert sequence atomic for competing requests while preserving the existing
-- append-only tables, triggers, and constraints.

create or replace function public.append_exploration_target_version(
  p_project_id uuid,
  p_target_id uuid,
  p_name text,
  p_target_type text default null,
  p_geological_context text default null,
  p_commodity_interest text[] default null,
  p_spatial_object_id uuid default null,
  p_positional_uncertainty_m numeric default null,
  p_positional_uncertainty_basis text default null,
  p_reason text default null
) returns jsonb
language plpgsql
security invoker
set search_path = public
as $$
declare
  v_target exploration_targets%rowtype;
  v_previous exploration_target_versions%rowtype;
  v_inserted exploration_target_versions%rowtype;
begin
  select * into v_target
  from exploration_targets
  where id = p_target_id and project_id = p_project_id
  for update;
  if not found then
    raise exception 'target % does not exist in this project', p_target_id;
  end if;

  select * into v_previous
  from exploration_target_versions
  where target_id = p_target_id and project_id = p_project_id
  order by version desc
  limit 1
  for update;
  if not found then
    raise exception 'target % has no version head', p_target_id;
  end if;

  insert into exploration_target_versions (
    project_id, target_id, version, supersedes_version_id, name,
    target_type, geological_context, commodity_interest, spatial_object_id,
    positional_uncertainty_m, positional_uncertainty_basis, reason
  ) values (
    p_project_id, p_target_id, v_previous.version + 1, v_previous.id, p_name,
    p_target_type, p_geological_context, p_commodity_interest, p_spatial_object_id,
    p_positional_uncertainty_m, p_positional_uncertainty_basis, p_reason
  ) returning * into v_inserted;

  return to_jsonb(v_inserted);
end;
$$;

create or replace function public.append_target_lifecycle_event(
  p_project_id uuid,
  p_target_id uuid,
  p_to_state text,
  p_reason text
) returns jsonb
language plpgsql
security invoker
set search_path = public
as $$
declare
  v_target exploration_targets%rowtype;
  v_previous target_lifecycle_events%rowtype;
  v_inserted target_lifecycle_events%rowtype;
  v_seq int;
  v_from_state text;
begin
  select * into v_target
  from exploration_targets
  where id = p_target_id and project_id = p_project_id
  for update;
  if not found then
    raise exception 'target % does not exist in this project', p_target_id;
  end if;

  select * into v_previous
  from target_lifecycle_events
  where target_id = p_target_id and project_id = p_project_id
  order by seq desc
  limit 1
  for update;

  if found then
    v_seq := v_previous.seq + 1;
    v_from_state := v_previous.to_state;
  else
    v_seq := 1;
    v_from_state := null;
  end if;

  insert into target_lifecycle_events (
    project_id, target_id, seq, from_state, to_state, reason
  ) values (
    p_project_id, p_target_id, v_seq, v_from_state, p_to_state, p_reason
  ) returning * into v_inserted;

  return to_jsonb(v_inserted);
end;
$$;

create or replace function public.append_target_evidence_link(
  p_project_id uuid,
  p_target_id uuid,
  p_evidence_id uuid,
  p_evidence_domain text,
  p_stance text,
  p_stance_reason text
) returns jsonb
language plpgsql
security invoker
set search_path = public
as $$
declare
  v_target exploration_targets%rowtype;
  v_previous target_evidence_links%rowtype;
  v_inserted target_evidence_links%rowtype;
  v_version int;
  v_supersedes uuid;
begin
  select * into v_target
  from exploration_targets
  where id = p_target_id and project_id = p_project_id
  for update;
  if not found then
    raise exception 'target % does not exist in this project', p_target_id;
  end if;

  select * into v_previous
  from target_evidence_links
  where target_id = p_target_id
    and project_id = p_project_id
    and evidence_id = p_evidence_id
  order by version desc
  limit 1
  for update;

  if found then
    v_version := v_previous.version + 1;
    v_supersedes := v_previous.id;
  else
    v_version := 1;
    v_supersedes := null;
  end if;

  insert into target_evidence_links (
    project_id, target_id, evidence_id, evidence_domain, stance,
    stance_reason, version, supersedes_link_id
  ) values (
    p_project_id, p_target_id, p_evidence_id, p_evidence_domain, p_stance,
    p_stance_reason, v_version, v_supersedes
  ) returning * into v_inserted;

  return to_jsonb(v_inserted);
end;
$$;

revoke all on function public.append_exploration_target_version(uuid, uuid, text, text, text, text[], uuid, numeric, text, text) from public, anon;
revoke all on function public.append_target_lifecycle_event(uuid, uuid, text, text) from public, anon;
revoke all on function public.append_target_evidence_link(uuid, uuid, uuid, text, text, text) from public, anon;
grant execute on function public.append_exploration_target_version(uuid, uuid, text, text, text, text[], uuid, numeric, text, text) to authenticated;
grant execute on function public.append_target_lifecycle_event(uuid, uuid, text, text) to authenticated;
grant execute on function public.append_target_evidence_link(uuid, uuid, uuid, text, text, text) to authenticated;
