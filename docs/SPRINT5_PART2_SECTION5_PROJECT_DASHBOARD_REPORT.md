# Sprint 5 Part 2 / Section 5 — Project Dashboard

## وضعیت

**IMPLEMENTED LOCALLY / TESTED LOCALLY — RUNTIME DATABASE VERIFICATION PENDING**

**Repository status:** This report describes the local implementation milestone. The consolidated Sprint 1–5 snapshot was subsequently committed and pushed to the official GeoNerva repository on `main`. No Supabase change was made.

Dashboard در مسیر `/projects/:projectId` ساخته شد. تمام داده‌های نمایش‌داده‌شده از APIهای موجود و project-scoped خوانده می‌شوند. هیچ Migration، تغییر Supabase، Commit، Push، Branch، PR، Merge یا Deploy انجام نشده است.

## فایل‌های ایجاد یا اصلاح‌شده

- `apps/web/app/projects/[projectId]/page.tsx` — Dashboard فارسی/RTL project-scoped.
- `apps/web/app/projects/page.tsx` — افزودن لینک Dashboard به کارت پروژه.
- `apps/web/public/manus-routes.json` — ثبت مسیر `/projects/:projectId`.
- `services/api/app/scientific_analysis/registry.py` — canonicalization و توابع Hash authoritative.
- `services/api/app/scientific_analysis/models.py` — Hash در ورودی Request برای سازگاری Legacy اختیاری شد؛ Execution همچنان Hash معتبر اجباری دارد.
- `services/api/app/scientific_analysis/orchestrator.py` — محاسبه Hash از Records و Parameters واقعی در Backend.
- `services/api/app/scientific_analysis/runner.py` — بررسی مستقل Hashهای canonicalized.
- `services/api/tests/test_sprint5_section4.py` — تست‌های focused برای Hash و canonicalization.
- `docs/SPRINT5_PART2_SECTION5_PROJECT_DASHBOARD_REPORT.md` — این گزارش.

## APIهای استفاده‌شده

Dashboard از APIهای موجود استفاده می‌کند و Aggregation Table یا مدل Persistence جدید ایجاد نمی‌کند:

- `GET /api/v1/projects/{project_id}` برای Overview پروژه.
- `GET /api/v1/projects/{project_id}/datasets` برای Datasetهای ثبت‌شده.
- `GET /api/v1/projects/{project_id}/datasets/{dataset_id}/status` برای Validation، Mapping و Materialization.
- `GET /api/v1/projects/{project_id}/laboratory/overview` برای Sample، Assay، Observation Set و Qualified/Censored counts.
- `GET /api/v1/projects/{project_id}/targets` برای Targetهای قابل مشاهده.
- `GET /api/v1/projects/{project_id}/scientific/analysis-requests` برای Request history.
- `GET /api/v1/projects/{project_id}/scientific/executions` برای Execution history، Algorithm Version و وضعیت علمی.

هیچ Endpoint جدید Dashboard در Backend اضافه نشد؛ بنابراین project isolation و احراز هویت همان قراردادهای موجود باقی مانده است.

## بخش‌های Dashboard

Dashboard شامل Project Overview، Dataset و Ingestion، Canonical Sample/Assay، Observation Set، Qualified/Censored results، وضعیت Dataset processing، Laboratory integrity، Target count، Scientific Analysis history و Pending Attention Items است.

وضعیت‌ها بین `0`، `UNAVAILABLE`، `NOT_ASSESSED` و وضعیت‌های واقعی API تفکیک می‌شوند. شکست جزئی API کل صفحه را از کار نمی‌اندازد و بخش مربوطه `UNAVAILABLE` نمایش می‌دهد. Dashboard به‌دلیل موفقیت HTTP هیچ وضعیت علمی سبز یا موفقیت ساختگی تولید نمی‌کند.

Pending Actions فقط از رکوردهای واقعی ساخته می‌شوند: Validation failed/incomplete، Mapping غیرتکمیل‌شده، Materialization غیرتکمیل‌شده، Executionهای blocked/failed/partial و وجود Qualified/Censored results. Recommendation عمومی یا علمی جدید تولید نمی‌شود.

## منابع قابل ردیابی Metricها

| Metric | Source |
|---|---|
| Project name/status/metadata | Project API |
| Dataset count و file metadata | Ingestion Dataset API |
| Validation/Mapping/Materialization | Dataset Status API برای هر Dataset |
| Canonical Sample count | Laboratory Overview |
| Canonical Assay Result count | Laboratory Overview |
| Observation Set count | Laboratory Overview |
| Qualified/Censored count | Laboratory Overview |
| Target count | Target Intelligence API |
| Analysis Request count | Scientific Execution API |
| Execution status/version | Scientific Execution API |
| QA/QC/Readiness جزئی | لینک مستقیم به Laboratory Workspace؛ Dashboard محاسبه مستقل نمی‌کند |

Process Test count، QA/QC classification جزئی، Method Comparability تفصیلی و Evidence count در API overview فعلی expose نشده‌اند؛ Dashboard آن‌ها را اختراع نمی‌کند و برای جزئیات به Workspaceهای مربوطه لینک می‌دهد.

## Section 5D — Hash و Provenance Clarification

1. **Input Snapshot Hash** در مسیر Execute توسط Backend محاسبه می‌شود. Hash ارسالی قبلی Request فقط Legacy/advisory است و authority نیست.
2. **Parameters Hash** توسط Backend و از دیکشنری Parameters واقعی محاسبه می‌شود. Frontend دیگر این Hash را ارسال نمی‌کند.
3. Canonicalization در نسخه نهایی Section 6 با serializer صریح و versioned انجام می‌شود: `CANONICAL_JSON_VERSION = "2.0.0"`. برای scientific hashing هیچ `default=str` یا fallback ضمنی وجود ندارد؛ Decimal، finite Float، Date، timezone-aware DateTime، null، boolean و typeهای unsupported سیاست صریح دارند. سپس SHA-256 روی UTF-8 bytes اعمال می‌شود.
4. Input Snapshot شامل `schema_version` و تمام Records واقعی است. Records بر اساس کلید پایدار شامل analyte، method context، unit، comparability group، result status، value_raw و canonical JSON مرتب می‌شوند.
5. بنابراین `value_raw`، qualified/censored status، `value_numeric`، unit، method context، source identifiers و provenance در Hash باقی می‌مانند، مشروط به آن‌که در Record ورودی موجود باشند. هیچ field علمی حذف یا به صفر تبدیل نمی‌شود.
6. `null` با `0` یکی نیست؛ precision و نوع مقدار در canonical JSON حفظ می‌شود؛ ordering رکوردها deterministic است؛ timestamp فقط زمانی وارد Hash می‌شود که واقعاً در Record یا Parameters وجود داشته باشد و Hash مربوط به runtime timestamp به‌صورت خودکار اضافه نمی‌شود.
7. الگوریتم Hash، SHA-256 است و خروجی با پیشوند `sha256:` ذخیره می‌شود.
8. Algorithm ID، Algorithm Version، implementation reference، artifact digest و Runtime Environment در Execution/Registry ثبت می‌شوند.
9. ورودی و Configuration بدون تغییر، Hash یکسان تولید می‌کنند. تغییر معنادار در Record یا Parameters Hash را تغییر می‌دهد.
10. Backend قبل از Runner Hash را محاسبه می‌کند و Runner آن را مستقل با همان canonicalization بررسی می‌کند. Hash ورودی Frontend نمی‌تواند Hash Execution را override کند.

برای حفظ backward compatibility، Hashهای موجود در Analysis Request اختیاری شده‌اند؛ اما `AlgorithmExecution` و `ScientificExecutionContext` فقط پس از محاسبه Backend Hash معتبر دریافت می‌کنند. این تغییر Schema یا Migration نیست و فقط قرارداد Pydantic محلی است.

## تست‌ها

- Focused Section 5/Hash + Phase C + Phase D + Runner: **19/19 PASS**
- Full Python Regression در این milestone: **295/295 PASS**؛ آخرین regression تجمیعی پس از Section 6: **301/301 PASS**.
- Backend compile/import و route registration: **PASS**؛ 64 route ثبت شد.
- TypeScript: **PASS**
- Next.js production build: **PASS**؛ مسیرهای `/projects/[projectId]` و `/projects/[projectId]/scientific-analysis` در Build تولید شدند.
- Route Manifest JSON validation: باید جداگانه با `python -m json.tool apps/web/public/manus-routes.json` اجرا شود؛ در این Section هیچ route API یا asset به Manifest اضافه نشده است.

تست‌های Hash پوشش می‌دهند: ورودی یکسان، تغییر Record، تغییر Parameters، ordering پایدار، حفظ qualified/raw values و تفکیک null از zero. تفکیک کامل UI aggregation و partial API failure با تست Runtime Database انجام نشده و باید در محیط اجرایی واقعی تکمیل شود.

## محدودیت‌ها و Blockerهای Section 6

Runtime PostgreSQL/Supabase، RLS، وجود جدول‌ها، داده واقعی و رفتار live API هنوز Verify نشده است. Persistence علمی همچنان چند Insert مستقل دارد و Transaction اتمیک نیست. Dashboard به محدودیت expose شدن برخی اطلاعات در API Laboratory و Target وابسته است. این محدودیت‌ها مانع اعلام Production Ready هستند، اما مانع ادامه توسعه محلی Section 6 نیستند؛ پیش از Runtime Verification، Section 6 باید همین مرزها را حفظ کند.

**Current consolidated validation:** Section 6 added **21/21 PASS** focused tests and the final Python regression is **301/301 PASS**. See [`SPRINT5_PART2_SECTION6_INTEGRATION_VALIDATION_REPORT.md`](SPRINT5_PART2_SECTION6_INTEGRATION_VALIDATION_REPORT.md). The repository snapshot is now tracked on GitHub; this does not imply runtime database verification.
