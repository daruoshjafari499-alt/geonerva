# Sprint 5 Part 2 / Section 4 — Scientific Analysis Interface

## وضعیت نهایی

**IMPLEMENTED LOCALLY / TESTED LOCALLY — RUNTIME DATABASE VERIFICATION PENDING**

این وضعیت به معنی Production Ready یا Runtime Verified نیست. هیچ Migration، RPC، تغییر Schema/Data در Supabase، Commit، Push، Branch، PR، Merge یا Deploy انجام نشده است.

## دامنه اجراشده

Scientific Analysis Workspace در مسیر `/projects/:projectId/scientific-analysis` ساخته شد و از قراردادهای موجود Phase C/D استفاده می‌کند. هیچ Algorithm، Model یا Engine موازی ایجاد نشده است. تنها الگوریتم قابل Discovery از Registry موجود، `descriptive-statistics@0.1.0` است.

## فایل‌های تغییرکرده

- `services/api/app/scientific_analysis/registry.py` — افزودن `list_versions()` برای Discovery نسخه‌های immutable موجود.
- `services/api/app/scientific_analysis/persistence.py` — افزودن `list_requests()` با project isolation و pagination bounded.
- `services/api/app/routers/scientific_execution.py` — افزودن GET فهرست Analysis Requestها و GET فهرست الگوریتم‌ها؛ هر دو از قراردادهای موجود استفاده می‌کنند و احراز هویت API حفظ شده است.
- `apps/web/app/projects/[projectId]/scientific-analysis/page.tsx` — Workspace فارسی/RTL متصل به API واقعی برای Observation Set، Registry، Request، Execute، History، Result، Trace و Human Review.
- `apps/web/public/manus-routes.json` — ثبت مسیر Scientific Analysis.
- `services/api/tests/test_sprint5_section4.py` — تست‌های focused Section 4.
- `docs/SPRINT5_PART2_SECTION4_SCIENTIFIC_ANALYSIS_REPORT.md` — این گزارش.

## APIهای مورد استفاده و موجود

- `GET /api/v1/projects/{project_id}/laboratory/observation-sets`
- `GET /api/v1/projects/{project_id}/scientific/algorithms`
- `POST /api/v1/projects/{project_id}/scientific/analysis-requests`
- `GET /api/v1/projects/{project_id}/scientific/analysis-requests`
- `POST /api/v1/projects/{project_id}/scientific/executions`
- `GET /api/v1/projects/{project_id}/scientific/executions`
- `GET /api/v1/projects/{project_id}/scientific/executions/{execution_id}/result`
- `GET /api/v1/projects/{project_id}/scientific/executions/{execution_id}/trace`
- `GET /api/v1/projects/{project_id}/scientific/executions/{execution_id}/reviews`
- `POST /api/v1/projects/{project_id}/scientific/executions/{execution_id}/reviews`
- `GET/POST /api/v1/projects/{project_id}/scientific/evidence-references`

## رفتار علمی و Integrity

- Registry منبع حقیقت نام و نسخه الگوریتم است؛ UI فهرست را از Registry می‌گیرد.
- `descriptive-statistics@0.1.0` تنها Algorithm قابل اجرا است.
- Readiness در Orchestrator ارزیابی می‌شود؛ در وضعیت `blocked`، Runner فراخوانی نمی‌شود و Result تولید نمی‌شود.
- در `ready_with_limitations`، Warning و Limitationها در Execution و Result حفظ می‌شوند.
- داده‌های qualified/censored/missing/not-reported به عدد قطعی یا صفر تبدیل نمی‌شوند.
- UI هیچ آمار، Threshold، QA/QC، Comparability یا Readiness را مجدداً محاسبه نمی‌کند.
- Human Review به‌صورت Event مستقل و append-only ثبت می‌شود؛ Execution موفق به‌تنهایی Scientific Approval نیست.
- Result مستقل و immutable باقی می‌ماند و با `execution_id` به اجرای مشخص متصل است.
- Trace، Input Manifest، Hashها، Algorithm Version و Runtime Environment از Orchestrator/Runner موجود حفظ می‌شوند.
- Recommendation Engine ساخته نشده و UI خروجی ساختگی تولید نمی‌کند.

## تست‌ها و شواهد

- Focused Section 4 + Phase D: **7/7 PASS**
- Full Python Regression: **292/292 PASS**
- Python `compileall`: **PASS**
- Backend import و Route Registration: **PASS**؛ 79 route در اپلیکیشن بارگذاری شد.
- TypeScript `pnpm exec tsc --noEmit`: **PASS**
- Next.js Production Build: **PASS**؛ مسیر Dynamic جدید در manifest build دیده شد.
- JSON Route Manifest validation: **PASS**
- Route Manifest شامل `/projects/:projectId/scientific-analysis` است.

## موارد خارج از اجرا یا Pending

- Runtime PostgreSQL/Supabase verification انجام نشده است.
- Persistence فعلی چند Insert مستقل PostgREST دارد و Transaction اتمیک نیست؛ Production Ready اعلام نمی‌شود.
- وجود واقعی جدول‌ها، RLS، Constraintها، RPCها، Triggerها و سیاست‌های Runtime در این Section تأیید نشده است.
- داده‌های واقعی Canonical در Runtime این Sandbox اجرا نشدند؛ UI برای اجرای واقعی Records و Readiness معتبر را از API/کاربر می‌خواهد و در نبود آن اجرای حدسی انجام نمی‌دهد.
- Approved QA/QC Rule Set Registry موجود نیست؛ Threshold عمومی اضافه نشده است.
- Comparability و Readiness از موتورهای موجود استفاده می‌کنند، اما این صفحه جایگزین API Laboratory نیست.
- Recommendation Engine پیاده‌سازی نشده است.
- هیچ Migration جدیدی ایجاد یا اجرا نشده است.

## وضعیت پذیرش بر اساس معیارها

| معیار | وضعیت |
|---|---|
| Analysis Request و project isolation | IMPLEMENTED AND TESTED LOCALLY |
| Algorithm Registry و نسخه `0.1.0` | IMPLEMENTED AND TESTED LOCALLY |
| Readiness enforcement | IMPLEMENTED AND TESTED در Orchestrator/Regression |
| QA/QC و Comparability integration | REUSED THROUGH EXISTING CONTRACTS; RUNTIME NOT VERIFIED |
| Descriptive Statistics | IMPLEMENTED AND TESTED LOCALLY |
| Result و Provenance | IMPLEMENTED AND TESTED LOCALLY |
| Trace و Evidence endpoints | IMPLEMENTED LOCALLY; RUNTIME NOT VERIFIED |
| Human Review append-only contract | IMPLEMENTED LOCALLY; RUNTIME NOT VERIFIED |
| Partial persistence behavior | DOCUMENTED; transactional atomicity NOT IMPLEMENTED |
| UI workflow | IMPLEMENTED AND BUILD-TESTED LOCALLY |
| Runtime Database / RLS / schema | PENDING — هیچ دسترسی/تغییر Runtime در این مرحله انجام نشد |

## حاکمیت تغییرات

کد فقط در محیط Sandbox محلی تغییر کرد. هیچ عملیات GitHub یا Supabase انجام نشد. به‌دلیل نبود `.git` در مسیر کاری فعلی، وضعیت Git قابل گزارش نیست؛ این موضوع به‌هیچ‌وجه به معنی Commit یا Push نیست و هیچ‌کدام انجام نشده‌اند.
