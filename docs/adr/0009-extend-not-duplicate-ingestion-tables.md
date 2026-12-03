# ADR-0009: Extend existing documents/datasets tables instead of new project_documents/project_datasets

**Decision**: Sprint 2 Part 1's ingestion foundation adds columns to the EXISTING `documents` and `datasets` tables (created in 0001_init.sql) rather than creating new `project_documents`/`project_datasets` tables as literally named in the Sprint 2 prompt.

**Context**: The Sprint 2 directive itself says "inspect the existing database/schema first, do not duplicate existing concepts." `documents` and `datasets` already model exactly what `project_documents`/`project_datasets` were asking for: a project-scoped uploaded artifact with provenance. Images are routed into `documents` with `document_type = 'image'` rather than a third table, since a field photo is provenance-wise identical to a report attachment (unstructured, project-scoped, immutable) — no separate table earns its keep for that distinction yet.

**Alternatives**: Creating new tables as literally named — rejected, would have produced two overlapping concepts (`documents` + `project_documents`) with no clear rule for which new code writes to which, directly against the directive's own instruction.

**Consequences**: `organization_id` is NOT duplicated onto `documents`/`datasets`/`ingestion_events` — it's derived via a join through `projects.organization_id`, keeping a single source of truth rather than a column that could drift out of sync. If this join becomes a real performance issue at scale, denormalizing is a one-line migration + ADR, not a redesign.
