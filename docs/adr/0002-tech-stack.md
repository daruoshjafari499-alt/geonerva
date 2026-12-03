# ADR-0002: Core technology stack

**Decision**: Next.js+TS (web), FastAPI+Python (API/AI/geospatial), PostgreSQL+PostGIS+pgvector, Supabase managed infra, React Native+Expo (mobile, future), GitHub monorepo.

**Context**: User directive locked these explicitly (Final Architecture Approval and Development Directive, section 1).

**Alternatives**: Considered but rejected — Node backend (weaker scientific/geo ecosystem), separate vector DB (unnecessary operational overhead alongside Postgres), polyrepo (slower shared-type iteration).

**Consequences**: All Sprint 1+ scaffolding follows this stack. Deviating requires a new ADR.
