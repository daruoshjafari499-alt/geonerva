# ADR-0003: Supabase as managed infrastructure

**Decision**: Supabase provides Postgres+PostGIS+pgvector, Auth, Storage, and RLS enforcement. No project is created until Sprint 1 actually needs it — schema/RLS/storage/auth architecture is designed first (DATA_MODEL.md, SECURITY.md).

**Context**: User directive section 2 — design first, create project only when required, user creates it manually (credentials never handled by the assistant).

**Alternatives**: Self-hosted Postgres + separate Auth/S3 — rejected, more operational surface for no clear benefit at this stage.

**Consequences**: Some vendor coupling accepted as a tradeoff for speed; mitigated by keeping domain/business logic in the API layer rather than Supabase-specific features wherever reasonable, so a future migration stays feasible.
