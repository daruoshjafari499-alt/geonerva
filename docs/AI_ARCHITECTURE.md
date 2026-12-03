# AI_ARCHITECTURE.md

## Principle
The AI is not a chatbot. It is an orchestrator over specialized reasoning services, grounded in structured data, Project Memory, and an Evidence Graph. Every significant conclusion is traceable to evidence with an explicit confidence/uncertainty, never presented as fact when data is insufficient.

## Components

**Mining AI Orchestrator** — determines intent, selects tools/services, retrieves project memory + relevant documents (RAG over `documents`/`document_extractions` via pgvector), evaluates evidence, produces structured output with confidence + uncertainty + missing-data flags.

**Specialized intelligence services** (called by the orchestrator, not one giant prompt):
`Document Intelligence, Geological Intelligence, Geochemical Intelligence, Geophysical Intelligence, Remote Sensing Intelligence, Drillhole Intelligence, Spatial Intelligence, Project Intelligence, Decision Intelligence, Report Intelligence`

**Project Memory** — versioned record of prior interpretations, targets (including rejected ones and why), decisions, and what evidence changed a conclusion. Backed by `interpretations`, `decisions`, `recommendations`, `model_versions` (see `DATA_MODEL.md`).

**Evidence Graph** — every recommendation links to the specific evidence rows (dataset, document, spatial location, method, model version, timestamp) that support it. Answers "why did the system say this?" with an actual chain, not a paraphrase.

**Execution model**: `READ → ANALYZE → SUGGEST → USER APPROVES → EXECUTE`. Sensitive actions (changing a model, deleting data, changing interpretation, submitting regulatory documents, modifying external software projects) always require explicit approval — never auto-executed.

## Algorithm Registry (starting set — extend per sprint)

| Domain | Algorithm | Input | Output | Validation status |
|---|---|---|---|---|
| Spatial | nearest-neighbor, buffer, intersection | geometries | spatial relationships | validated (standard PostGIS ops) |
| Geochemistry | descriptive stats, detection-limit handling | assay table | summary stats | validated |
| Geochemistry | PCA, clustering, anomaly detection | assay table | components/clusters/anomalies | experimental — requires domain review before use in targeting |
| Geophysics | filtering, gridding | grid data | processed grid | experimental — needs geophysicist validation |
| Remote sensing | band ratios / spectral indices | imagery | index rasters | validated (standard formulas), interpretation experimental |
| Drilling | desurvey, compositing | collar/survey/intervals | 3D point/interval data | validated (standard method) |
| Geostatistics | variography, kriging, IDW | sample data | interpolated surface | not sufficiently validated for resource decisions — flag clearly in UI |

Every new algorithm added must ship with: purpose, input, output, assumptions, method, implementation location, version, validation status, limitations — no exceptions.

## Uncertainty
First-class field on `interpretations`/`recommendations`: `confidence (low/medium/high)`, tied explicitly to evidence completeness — not merged with "geological certainty", which is a human/professional judgment the system never claims to make.

## Future-AI compatibility (Sprint 2 Part 3 note)
The Schema Mapping layer (`services/api/app/mapping/`, ADR-0014) is deliberately deterministic and rule-based — no LLM, no ML classifier — but its output (`schema_mapping_results`: source field → canonical field, confidence, reason, human-confirmed status) is exactly the kind of structured, evidence-linked input a future AI Geological Reasoning Engine will need to consume. A future AI layer reading confirmed mappings gets a dataset it can trust was human-reviewed, with full traceability back to the source column and the rule that produced the original suggestion — it does not need to (and should not) re-guess column meaning itself. No AI/LLM component exists yet in the mapping or validation layers, and none is planned until a dedicated AI Architecture sprint.

## Evaluation
AI outputs are tested for: hallucination, evidence grounding, source attribution, confidence calibration, consistency across repeated runs. No algorithm graduates from `experimental` without this.
