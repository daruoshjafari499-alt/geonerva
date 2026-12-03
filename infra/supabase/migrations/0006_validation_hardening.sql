-- 0006_validation_hardening.sql
-- Sprint 2 / Part 3 directive §21 — hardening two issues found in Part 2's
-- validation schema before building Part 3 on top of it.
--
-- Issue 1: validation_runs.dataset_id / document_id were ON DELETE CASCADE.
-- Deleting a dataset (owners/org admins can, per 0002's datasets_delete
-- policy) would silently erase its entire validation history —
-- contradicting the "validation history is append-only, preserved for
-- Project Memory" principle stated in 0005 and docs/ROADMAP.md. Fixed by
-- changing to ON DELETE SET NULL: the validation_runs/validation_results
-- rows survive as an orphaned-but-intact historical record.
--
-- Issue 2: the validation_runs_update RLS policy (0005) allows an
-- editor/owner to update ANY column, including project_id, dataset_id,
-- document_id, created_by, created_at — RLS's USING/WITH CHECK can gate
-- *whether* a row is updatable, not *which columns* change within it.
-- Fixed with a BEFORE UPDATE trigger that rejects changes to those identity
-- fields, while still allowing dataset_id/document_id to be cleared to NULL
-- (needed for the ON DELETE SET NULL fix above to work at all).

-- ===== Issue 1: preserve history on delete =====

alter table validation_runs drop constraint validation_runs_target_check;
-- The original check ("document_id is not null or dataset_id is not null")
-- is no longer an invariant we can guarantee: after SET NULL, a run can
-- legitimately end up with both null, representing "the source this run
-- validated was later deleted." The engine still always sets one of them
-- at creation time (enforced in application code, not the DB) -- this
-- constraint only stops us from preserving history through a deletion.

alter table validation_runs drop constraint validation_runs_dataset_id_fkey;
alter table validation_runs
  add constraint validation_runs_dataset_id_fkey
  foreign key (dataset_id) references datasets(id) on delete set null;

alter table validation_runs drop constraint validation_runs_document_id_fkey;
alter table validation_runs
  add constraint validation_runs_document_id_fkey
  foreign key (document_id) references documents(id) on delete set null;

-- validation_results.validation_run_id keeps ON DELETE CASCADE: that
-- relationship is "a run's own findings", not "a run's link to a source
-- artifact" -- if a validation_runs row itself is ever removed (no policy
-- lets an end-user session do this; only service-role/admin cleanup could),
-- its findings correctly go with it.

-- ===== Issue 2: protect identity fields from arbitrary UPDATE =====

create or replace function app.prevent_validation_run_identity_change()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if new.project_id is distinct from old.project_id
     or new.created_by is distinct from old.created_by
     or new.created_at is distinct from old.created_at
  then
    raise exception 'Cannot modify project_id, created_by, or created_at on an existing validation_runs row';
  end if;

  -- dataset_id/document_id may only transition to NULL (the ON DELETE SET
  -- NULL path above) -- never reassigned to a different, non-null id.
  if new.dataset_id is distinct from old.dataset_id and new.dataset_id is not null then
    raise exception 'Cannot reassign dataset_id on an existing validation_runs row';
  end if;
  if new.document_id is distinct from old.document_id and new.document_id is not null then
    raise exception 'Cannot reassign document_id on an existing validation_runs row';
  end if;

  return new;
end;
$$;

drop trigger if exists validation_runs_protect_identity on validation_runs;
create trigger validation_runs_protect_identity
  before update on validation_runs
  for each row execute function app.prevent_validation_run_identity_change();

-- validation_results has no UPDATE policy at all (0005) -- so this same
-- class of problem doesn't apply there; nothing to change.
