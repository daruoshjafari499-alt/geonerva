# GeoNerva — Scientific Execution Persistence Design

**Status: DRAFT / NOT FOR EXECUTION**

این سند فقط طراحی آینده است. هیچ جدول، Migration، Schema یا Data در این Phase ایجاد یا اجرا نشده است.

## اصول

- تمام جدول‌ها Project-scoped و با `project_id` مستقیم برای RLS خواهند بود.
- Canonical Assay و Evidence موجود بازاستفاده می‌شوند؛ مدل موازی برای آن‌ها ساخته نمی‌شود.
- Execution، Result، Stage Trace، Evidence Reference و Scientific Review Event append-only هستند.
- اصلاح نتیجه با UPDATE انجام نمی‌شود؛ اجرای جدید یا Review Event جدید ثبت می‌شود.
- Cross-project reference با FK و Trigger دفاعی کنترل می‌شود.
- `BLOCKED` Execution هیچ Analysis Result موفقی تولید نمی‌کند.

## Mapping پیشنهادی

| Domain Contract | Persistence پیشنهادی | رابطه اصلی |
|---|---|---|
| ObservationSet | `scientific_observation_sets` | project + materialization run |
| LaboratoryObservation | `scientific_laboratory_observations` | FK به canonical sample و assay |
| MethodContext | `scientific_method_contexts` | versioned، supersedes |
| QAQCRuleSet | `scientific_qaqc_rule_sets` | immutable version |
| QAQCEvaluation | `scientific_qaqc_evaluations` | observation set + rule set |
| ComparabilityAssessment | `scientific_comparability_assessments` | method pair + rule set |
| ScientificReadinessResult | `scientific_readiness_results` | execution/request scoped |
| AlgorithmDefinition/Version | `scientific_algorithm_definitions` و `scientific_algorithm_versions` | unique algorithm/version |
| AlgorithmExecution | `scientific_algorithm_executions` | manifest + context + runtime |
| InputManifest | `scientific_input_manifests` | immutable snapshot |
| AnalysisResult | `scientific_analysis_results` | one result per execution |
| Evidence Reference | `scientific_evidence_references` | FK به موجود `evidence` |
| Human Review Event | `scientific_review_events` | append-only + supersedes |
| Execution Stage Trace | `scientific_execution_stage_traces` | FK به execution |

نام‌های بالا پیشنهادی‌اند و تا بررسی نهایی Schema و تأیید Product Owner قابل اجرا نیستند.

## ERD منطقی

```text
projects
  ├── observation_sets ── laboratory_observations ── canonical_samples
  │                                      └────────── canonical_assay_results
  ├── algorithm_executions ── input_manifests
  │          ├── execution_stage_traces
  │          ├── analysis_results
  │          ├── scientific_evidence_references ── evidence (existing)
  │          └── scientific_review_events
  ├── qaqc_rule_sets ── qaqc_evaluations
  ├── comparability_rule_sets ── comparability_assessments
  └── readiness_results
```

## Constraints و RLS

- `project_id` هر مرجع باید با Owner Project منطبق باشد.
- `execution_id` در Result یکتا و immutable است.
- `analysis_results.execution_id` یکتا است.
- Hashها با Schema Version ذخیره می‌شوند: input snapshot، parameters، execution configuration و output.
- Root version باید `1` باشد؛ نسخه بعدی باید دقیقاً `previous + 1` باشد.
- `supersedes_*` نباید self-reference داشته باشد و یک successor بیشتر نداشته باشد.
- هیچ UPDATE/DELETE Policy برای Execution، Result، Trace، Evidence Reference و Review Event پیشنهاد نمی‌شود.
- SELECT برای اعضای Project و INSERT برای owner/editor طبق الگوی موجود `app.*` پیشنهاد می‌شود.
- Triggerهای SECURITY DEFINER فقط برای Cross-project، lineage و version arithmetic استفاده شوند.

## RPC/Concurrency آینده

اگر API به append همزمان نیاز داشته باشد، الگوی قفل‌کردن ردیف immutable identity موجود در Migrationهای Target Intelligence قابل استفاده مجدد است. RPC باید Execution قبلی را overwrite نکند و برای Re-run یک شناسه جدید بسازد.

## وضعیت Runtime

این سند Design است؛ PostgreSQL، pgTAP، RLS، RPC و Supabase Runtime در این Phase اجرا نشده‌اند.
