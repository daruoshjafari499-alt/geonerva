-- 0008_human_review.sql
-- Sprint 2 / Part 4 -- Data Preview & Human Review.
--
-- Core principle: a human decision is an EVENT, not a mutation. This table
-- is append-only -- no UPDATE or DELETE policy exists for any role, and
-- reviewer_id defaults to auth.uid() so the API never has to assert who the
-- caller is (same trust boundary as every other table: RLS/Postgres, not
-- application code). schema_mapping_results itself (the engine's original
-- suggestion -- source_field, canonical_field, confidence, mapping_method,
-- reason) is NEVER written to by this migration or by the review flow built
-- on top of it. "Current status" is computed by the API from the latest
-- mapping_reviews row per result, not cached back onto schema_mapping_results
-- (see ADR-0015 for why this is safer than a status-cache column).

create table mapping_reviews (
  id uuid primary key default uuid_generate_v4(),
  schema_mapping_result_id uuid not null references schema_mapping_results(id) on delete restrict,
  project_id uuid not null references projects(id) on delete cascade,
  reviewer_id uuid references auth.users(id) default auth.uid(),
  decision text not null check (decision in ('approve', 'reject')),
  -- Human Override (directive §16-17): the canonical field the human chose,
  -- ONLY when it differs from what the engine originally suggested. NULL
  -- means "I accept the engine's suggested canonical_field as-is." A
  -- non-null value here is itself an audited fact -- it does not change
  -- schema_mapping_results.canonical_field, which stays exactly what the
  -- engine proposed, forever.
  canonical_field_override text,
  reason text,
  created_at timestamptz not null default now()
);

-- ON DELETE RESTRICT (not CASCADE, not SET NULL): a schema_mapping_result
-- with review history attached can never be deleted out from under its
-- audit trail. (In practice no DELETE policy exists on schema_mapping_results
-- anyway -- this is defense in depth for any future service-role cleanup.)

create index idx_mapping_reviews_result on mapping_reviews(schema_mapping_result_id);
create index idx_mapping_reviews_project on mapping_reviews(project_id);
create index idx_mapping_reviews_created on mapping_reviews(schema_mapping_result_id, created_at desc);

alter table mapping_reviews enable row level security;

-- Same read/write split as every other project-scoped table: any project
-- member can read the audit trail; only editor/owner (or org owner/admin)
-- can record a decision. Deliberately NO UPDATE and NO DELETE policy for
-- ANY role -- once a review event is written, it is permanent. Correcting a
-- mistaken approval means recording a NEW reject event, not editing the old
-- approve event out of existence (directive §6).

create policy mapping_reviews_select on mapping_reviews
  for select
  using (app.is_project_member(project_id) or app.current_project_org_role(project_id) in ('owner', 'admin'));

create policy mapping_reviews_insert on mapping_reviews
  for insert
  with check (
    app.current_project_role(project_id) in ('owner', 'editor')
    or app.current_project_org_role(project_id) in ('owner', 'admin')
  );

-- Data-integrity guard: project_id on a review must match the project_id of
-- the schema_mapping_result it targets. Without this, an editor of Project A
-- could pass an arbitrary schema_mapping_result_id from Project B alongside
-- their own project_id and satisfy the RLS check above while writing a
-- cross-project, mismatched audit row.

create or replace function app.validate_mapping_review_target()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
declare
  target_project_id uuid;
begin
  select project_id into target_project_id
  from schema_mapping_results
  where id = new.schema_mapping_result_id;

  if target_project_id is null then
    raise exception 'schema_mapping_result_id % does not exist', new.schema_mapping_result_id;
  end if;

  if target_project_id is distinct from new.project_id then
    raise exception 'project_id does not match the project_id of the referenced schema_mapping_result';
  end if;

  return new;
end;
$$;

create trigger mapping_reviews_validate_target
  before insert on mapping_reviews
  for each row execute function app.validate_mapping_review_target();
