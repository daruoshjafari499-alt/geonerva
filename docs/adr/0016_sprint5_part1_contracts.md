# ADR-0016: Sprint 5 / Part 1 Contract Finalization

- Status: Accepted for local Phase A implementation
- Date: 2026-11-30
- Scope: Local domain contracts and deterministic synthetic execution only

## Context

GeoNerva already has Canonical Sample and Canonical Assay Result entities. Sprint 5 requires laboratory context, QA/QC, and independently versioned scientific algorithms without duplicating those canonical entities.

## Decisions

1. A Laboratory Observation is an immutable/versioned context record anchored to exactly one `canonical_sample_id` and one `canonical_assay_result_id` for assay observations. Result identity and result fields are projected from Canonical Assay; they are not stored redundantly in Observation.
2. Observation Set owns a default immutable/versioned Method Context. An Observation may override it with another versioned Method Context.
3. Observation Status, Laboratory Result Status, and Interpretation Readiness are separate dimensions.
4. Method vocabularies are controlled and extensible identifiers, not closed Python enums.
5. Analyte-specific Method Performance stores detection/quantification limits, measurement range, unit, matrix, uncertainty, limitations, and provenance.
6. QA/QC is an independent subsystem. Standard, Blank, Duplicate, Replicate, and Batch Control have explicit relationships and versioned evaluations. QA/QC failure never mutates or deletes raw/Canonical data.
7. Non-assay process tests use a separate Process Test Observation/Result contract and retain Canonical Sample as identity.
8. Phase A uses a code-backed algorithm registry. Definitions and versions are immutable after execution. The design is DB-ready but no migration is applied.
9. Every execution contains an immutable Input Manifest, SHA-256 parameter and snapshot hashes, algorithm version, artifact identity, and sanitized runtime environment.
10. The first algorithm is deterministic Descriptive Statistics. It groups by analyte, unit, method context, and approved comparability group; qualified/censored and missing values are not silently numeric.
11. Analysis Request/Result is the only dependency boundary between Laboratory Intelligence and Scientific Analysis Algorithms.
12. Human review is mandatory for interpretations, follow-up recommendations, material limitations, and QA/QC failures. Simple descriptive statistics remain explicitly `unreviewed`.

## Consequences

The current implementation is local and pure Python. No database persistence, RLS, API route, or Supabase migration is introduced in Phase A. Future persistence must reference existing Canonical tables with foreign keys and append-only lineage.

## Phase B extension

QA/QC and Method Comparability are implemented as independent pure rule engines. Rule Sets are explicit, versioned, parameter-driven, and immutable-by-convention. The default comparability decision is `not_assessed`; an explicit published rule is required before declaring comparability. Scientific Readiness consumes scoped QA/QC results and algorithm policy rather than globally blocking every analysis.
