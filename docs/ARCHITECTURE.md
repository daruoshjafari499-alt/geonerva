# ARCHITECTURE.md — Mining Intelligence Platform

Status: **Approved (Sprint 0)**. Changes to decisions here require a new ADR, not a silent edit.

## 1. System diagram (conceptual)

```
User (Mine Owner / Professional)
        │
   Web (Next.js)         Mobile (future, React Native — Field Intelligence Client)
        │                          │
        └───────────────┬──────────┘
                         │
                   API (FastAPI, /api/v1)
                         │
                AI Orchestrator (Mining AI Orchestrator)
                         │
     ┌──────────┬────────┴────────┬─────────────┬───────────────┐
     │          │                 │              │               │
Geological  Geochemical      Geophysical    Spatial/GIS     Decision/
Intelligence Intelligence    Intelligence   Intelligence    Roadmap
     │          │                 │              │               │
     └──────────┴────────┬────────┴──────────────┴───────────────┘
                         │
        PostgreSQL + PostGIS + pgvector (Supabase managed)
                         │
              Supabase Storage (raw files, rasters, docs)
                         │
        Integration Hub → Adapters → External Tools (QGIS, Leapfrog, Datamine, …)
```

## 2. Layer map (summary)

| # | Layer | Responsibility |
|---|---|---|
| 1 | Project & User | orgs, users, projects, roles, permissions, jurisdictions, audit |
| 2 | Universal Data Ingestion | accept heterogeneous files, never destroy originals, full provenance |
| 3 | Data Validation / QA-QC | raw → validated → interpreted, spatial/drillhole/geochem/logging checks |
| 4 | Universal Mining Data Model | canonical entities (see `DATA_MODEL.md`) |
| 5 | Geology + GIS Core | PostGIS, coordinate transforms, spatial analysis, mapping |
| 6 | Geochemistry Engine | stats, anomaly detection, PCA, thresholds, pathfinders |
| 7 | Geophysics + Remote Sensing | filtering, gridding, spectral indices, lineament extraction |
| 8 | Drilling + 3D Earth Model | desurvey, compositing, sections, model versioning |
| 9 | AI Geological Reasoning Engine | RAG + Project Memory + Evidence Graph + tool calling |
| 10 | Exploration Targeting / Next-Best-Action | explainable, versioned evidence fusion |
| 11 | Project Decision & Roadmap Engine | what to do next, why, what it will answer |
| 12 | Regulatory / Jurisdiction | jurisdiction-abstracted document/status workflow |
| 13 | Integration Hub | Capability Registry → Tool Registry → Adapters |

## 2a. Data pipeline (Sprint 2 — implemented through Part 3)

```
SOURCE ARTIFACT (immutable, Storage)
        │
   INGESTION (Part 1: documents/datasets tables, ingestion_events, sha256)
        │
   VALIDATION (Part 2: validation_runs/validation_results — file, structural,
        │       data quality, non-authoritative type detection, domain
        │       validators; dataset profiling)
        │
   SCHEMA MAPPING (Part 3: schema_mapping_runs/schema_mapping_results —
        │       deterministic alias/context rules against a Canonical
        │       Schema Registry; every suggestion needs human confirmation)
        │
   DATA PREVIEW (Part 4: joins mapping results + validation-profile sample
        │       values + review history into one human-readable view —
        │       read-only, no new data is created here)
        │
   HUMAN REVIEW (Part 4: mapping_reviews — append-only approve/reject/
        │       override EVENTS; a suggestion never auto-becomes confirmed)
        │
   CANONICAL MATERIALIZATION (Sprint 3 Part 1: canonical_samples/
        │       drillholes/intervals/coordinates/assay_results — built
        │       ONLY from human-approved mappings; append-only, immutable)
        │
   PROJECT MEMORY & PROVENANCE (Sprint 3 Part 2, hardened Phase A:
        │       project_memory_entries + memory_provenance_links — facts/
        │       notes/decisions not already captured by a pipeline table,
        │       linked to any existing pipeline record OR a piece of
        │       Evidence via a typed, FK-enforced pointer; fully immutable,
        │       STRICTLY LINEAR versioning by supersession — one successor
        │       max per entry, enforced by a DB UNIQUE constraint)
        │
   EVIDENCE & UNCERTAINTY (Sprint 3 Part 3: evidence — typed, strength-
        │       rated claims with mandatory reasons, same linear-lineage
        │       versioning reused from Part 2; evidence_provenance_links —
        │       same 14-target pattern; evidence_conflicts — disagreeing
        │       evidence preserved, never silently dropped;
        │       uncertainty_assessments — known/unknown/uncertain/
        │       conflicting/not_assessed, unknown is never coerced to
        │       false or zero)
        │
   GIS PROJECT INTELLIGENCE (Sprint 3 Part 4: canonical_spatial_objects
        │       extended with real PostGIS geometry; canonical_coordinate_
        │       geometries — Part 1's raw coordinates materialized into
        │       geometry ONLY when an explicit, unambiguous CRS was
        │       declared, never guessed; RLS-safe GeoJSON read views;
        │       MapLibre GL JS web map)
        │
   SCIENTIFIC PROFILE (Sprint 4 Part 1, code-complete — migration 0013 NOT applied:
        │       versioned human-entered project context + live data inventory view;
        │       Knowledge = deterministic projection over evidence/uncertainty, not stored)
        │
   [future] SCIENTIFIC PROCESSING / AI REASONING (not built yet)
```
Every stage is read-only with respect to the stages before it. Nothing in this pipeline auto-advances a suggestion to a confirmed, authoritative state, nothing generates a memory entry or evidence claim without a human or an existing, evidence-linked record behind it, nothing here draws a scientific conclusion, and nothing in the GIS layer ever places a point on the map without an explicit, source-declared coordinate reference system.

Full detail for each layer is in the original architecture brief; this file is the living, authoritative summary — update it as layers are implemented.

## 3. Technology stack

| Layer | Technology | Reason | Alternatives considered | Risk |
|---|---|---|---|---|
| Web frontend | Next.js + React + TypeScript | type safety, SSR, mobile-shared TS packages | Remix, SvelteKit | low |
| Backend API | Python + FastAPI | scientific/geospatial/AI ecosystem, async, OpenAPI | Node/NestJS | low |
| Scientific computing | Python (NumPy, Pandas, SciPy, scikit-learn, PyTorch) | domain standard | Julia, R | low — add libs only with justification |
| Geospatial | GDAL, Rasterio, GeoPandas, Shapely, PyProj | open-source geospatial standard | commercial-only SDKs | low |
| Database | PostgreSQL + PostGIS + pgvector | spatial + vector in one engine, mature | separate vector DB | low |
| Managed infra | Supabase | Postgres+Storage+Auth+RLS+Realtime in one, fast to stand up | self-hosted Postgres + Auth0 + S3 | medium — vendor coupling, mitigated by keeping business logic out of Supabase-specific features where reasonable |
| File storage | Supabase Storage | integrated with DB/RLS | S3 direct | low |
| Mobile (future) | React Native + TypeScript, Expo default | shared TS types with web, fast iteration; can eject to bare/native if GNSS/RTK/offline needs demand it | Flutter, native iOS/Android | medium — revisit at Mobile Sprint 0 |
| Async jobs | Celery (or lightweight queue) + Supabase Edge Functions for light tasks | heavy raster/3D/AI jobs need real workers | Supabase-only cron | low |
| Version control | GitHub, monorepo | single source of truth, shared packages | polyrepo | low |

## 4. Decisions locked by directive (see ADRs)

- Supabase is the accepted managed infrastructure (ADR-0003). Do not stand up a project manually yet — schema/migration/RLS/storage/auth architecture is designed first (this doc + `DATA_MODEL.md` + `SECURITY.md`); the user creates the actual Supabase project only when Sprint 1 needs it (see `DEVELOPMENT.md`).
- No mining operational cost engine in core product (ADR-0004). SaaS commercialization (orgs/plans/entitlements) is architected but billing is not implemented early.
- Jurisdiction is abstracted, not hard-coded to Iran (ADR-0005): `Organization → Project → Country → Jurisdiction → Regulatory Framework → Requirements → Workflow`. Iran is the first jurisdiction, not the only one.
- Integration Hub exists from day one as an architecture (Capability Registry → Tool Registry → Adapter), but only MVP-critical adapters are built now; commercial tools without public APIs get file-based interoperability (import → normalize → internal model → export), not automation.
- Every algorithm has a validation status (implemented / validated / experimental / not sufficiently validated) — tracked in `AI_ARCHITECTURE.md`'s Algorithm Registry.
- Uncertainty is a first-class field on interpretations/recommendations, never conflated with AI confidence.

## 5. MVP boundary (explicit exclusions)

Not built in MVP (architected for, deferred): advanced 3D geological modelling, full resource estimation, advanced geophysical inversion, full mine planning, full mobile app, complex drone integration, full billing, advanced regulatory automation, full external-software automation.

## 6. Open items requiring a user decision later

These are flagged, not blocking Sprint 1:
- Which specific commercial mining software (if any) gets a real adapter first — needs a business call on which client/partner needs it.
- Pricing/plan tiers for SaaS commercialization — business decision, out of scope until billing sprint.
- First non-Iran jurisdiction to formally model — only needed when a real project requires it.
