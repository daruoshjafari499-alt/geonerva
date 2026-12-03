# API.md

Base path: `/api/v1`. Domain-driven, not endpoint-sprawl.

> The routes below are the current API surface. All project-scoped routes require a bearer token; the Supabase client passes that token through to Postgres RLS. Target Intelligence is implemented as a local draft API backed by migrations `0014` and prepared atomic-append migration `0015`; database runtime validation remains a separate non-production step.

| Method | Path |
|---|---|
| `GET` | `/api/v1/projects/{project_id}/gis/layers` |
| `GET` | `/api/v1/projects/{project_id}/gis/spatial-objects` |
| `GET` | `/api/v1/projects/{project_id}/gis/samples` |
| `GET` | `/api/v1/projects/{project_id}/gis/drillhole-collars` |
| `POST` | `/api/v1/projects/{project_id}/gis/coordinates/{canonical_coordinate_id}/spatialize` |
| `GET` | `/api/v1/projects/{project_id}/gis/spatial-objects/{spatial_object_id}` |
| `GET` | `/health` |
| `GET` | `/api/v1/projects/{project_id}/documents` |
| `GET` | `/api/v1/projects/{project_id}/datasets` |
| `POST` | `/api/v1/projects/{project_id}/documents` |
| `POST` | `/api/v1/projects/{project_id}/datasets` |
| `POST` | `/api/v1/projects/{project_id}/datasets/{dataset_id}/map` |
| `GET` | `/api/v1/projects/{project_id}/schema-mapping-runs/{run_id}` |
| `GET` | `/api/v1/projects/{project_id}/schema-mapping-runs/{run_id}/results` |
| `PATCH` | `/api/v1/projects/{project_id}/schema-mapping-results/{result_id}` |
| `POST` | `/api/v1/projects/{project_id}/memory` |
| `GET` | `/api/v1/projects/{project_id}/memory` |
| `GET` | `/api/v1/projects/{project_id}/memory/{entry_id}` |
| `GET` | `/api/v1/projects/{project_id}/memory/{entry_id}/lineage` |
| `GET` | `/api/v1/projects/{project_id}/schema-mapping-runs/{run_id}/preview` |
| `POST` | `/api/v1/projects/{project_id}/schema-mapping-results/{result_id}/review` |
| `GET` | `/api/v1/projects` |
| `GET` | `/api/v1/projects/{project_id}/scientific-profile` |
| `GET` | `/api/v1/projects/{project_id}/data-inventory` |
| `GET` | `/api/v1/projects/{project_id}/knowledge` |
| `GET` | `/api/v1/projects/{project_id}/knowledge/{evidence_id}` |
| `POST` | `/api/v1/projects/{project_id}/datasets/{dataset_id}/validate` |
| `GET` | `/api/v1/projects/{project_id}/validation-runs/{run_id}` |
| `GET` | `/api/v1/projects/{project_id}/validation-runs/{run_id}/results` |
| `GET` | `/api/v1/projects/{project_id}/datasets/{dataset_id}/profile` |
| `GET` | `/api/v1/projects/{project_id}/targets` |
| `POST` | `/api/v1/projects/{project_id}/targets` |
| `GET` | `/api/v1/projects/{project_id}/targets/{target_id}` |
| `GET` | `/api/v1/projects/{project_id}/targets/{target_id}/versions` |
| `POST` | `/api/v1/projects/{project_id}/targets/{target_id}/versions` |
| `POST` | `/api/v1/projects/{project_id}/targets/{target_id}/lifecycle` |
| `GET` | `/api/v1/projects/{project_id}/targets/{target_id}/lifecycle` |
| `POST` | `/api/v1/projects/{project_id}/targets/{target_id}/evidence-links` |
| `GET` | `/api/v1/projects/{project_id}/targets/{target_id}/evidence-links` |
| `GET` | `/api/v1/projects/{project_id}/targets/{target_id}/intelligence` |

(40 routes.)


| Domain | Purpose | Sprint |
|---|---|---|
| `/auth` | session/user via Supabase Auth | 1 |
| `/organizations` | org CRUD, membership | 1 |
| `/projects` | project CRUD, members, jurisdiction | 1 |
| `/datasets` | upload, list, provenance | 1–2 |
| `/documents` | upload, extraction status | 2 |
| `/geology`, `/geochemistry`, `/geophysics`, `/remote-sensing` | domain data CRUD + analysis triggers | 2–4 |
| `/drillholes` | collars/surveys/intervals/composites | 2–3 |
| `/targets` | target generation/list/compare | 3–4 |
| `/models` | geological model versions | 3–4 |
| `/evidence` | evidence graph queries ("why did the system say this") | 3 |
| `/recommendations` | next-best-action | 3–4 |
| `/roadmap` | project stage, maturity map | 2 |
| `/field` | mobile sync endpoints | future |
| `/integrations` | capability/tool registry, adapter status | 2+ |
| `/ai` | orchestrator entry point (assistant queries) | 2+ |

All endpoints require authentication except public marketing site content (which lives outside this API, per `ARCHITECTURE.md` §Public site vs app separation). Every endpoint is project- or org-scoped and enforced by RLS at the database layer, not just application logic.
