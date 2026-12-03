# GeoNerva — Sprint 5 / Part 1 / Phase D
## Scientific Persistence & API Integration — Local Implementation Report

**Status: COMPLETE WITH LIMITATIONS**  
**Scope: local implementation and validation only**  
**Date: 2026-12-01**

## خلاصه اجرایی

Phase D در محیط محلی پیاده‌سازی و اعتبارسنجی شد. Persistence Repository، Runtime Defaults، Router مربوط به Scientific Execution، ثبت Router در FastAPI، Migration Draft مستنداتی و تست‌های Phase D تکمیل هستند. `AnalysisResult` با `result_id` مستقل از `execution_id` در Python و TypeScript هماهنگ شد.

هیچ Migration اجرا نشد، هیچ Schema یا Data در Supabase تغییر نکرد، و هیچ Commit، Push، Branch، Pull Request یا Merge در GitHub انجام نشد.

## Changed Files

فایل‌ها و بخش‌های مربوط به Phase D که در محیط محلی ایجاد یا اصلاح شده‌اند:

- `services/api/app/scientific_analysis/persistence.py`
  - ذخیره و بازیابی Request، Execution، Context، Stage Trace، Result، Evidence Reference و Review Event.
  - تمام خواندن‌ها با `project_id` محدود و دارای سقف خواندن هستند.
  - Result با `result_id` مستقل ذخیره می‌شود.
  - خطاها از `execute_or_http` ترجمه می‌شوند.
- `services/api/app/scientific_analysis/defaults.py`
  - Registry و Runtime Environment پیش‌فرض برای Descriptive Statistics.
- `services/api/app/routers/scientific_execution.py`
  - Endpointهای ایجاد Request، شروع Execution، بازیابی Execution و Result، History، Trace، Evidence و Review.
  - استفاده از `get_request_client` موجود؛ Authorization دوم ایجاد نشده است.
  - بررسی تطابق `project_id` در Path و Payload.
- `services/api/app/main.py`
  - ثبت Router Phase D.
- `services/api/tests/test_sprint5_phase_d.py`
  - Mapping Persistence، جدایی Execution/Result، Project Isolation و Router Registration.
- `packages/types/scientific-analysis.ts`
  - هماهنگ‌سازی `AnalysisResult` با `resultId` مستقل، مشخصات Algorithm/Output Schema، `outputHash` و `scientificStatus`.
  - تکمیل اختیاری فیلدهای Hash/Policy در `InputManifest`.
- `docs/SCIENTIFIC_EXECUTION_MIGRATION_DRAFT.sql`
  - فقط Draft مستنداتی با صراحت `DRAFT / NOT FOR EXECUTION`.
- `docs/SCIENTIFIC_EXECUTION_PERSISTENCE_DESIGN.md`
  - طراحی Persistence، RLS، Append-only، Concurrency و محدودیت Runtime.

## معماری نهایی Phase D

جریان اجرای محلی به شکل زیر است:

1. درخواست API از طریق Supabase Client احراز هویت‌شده دریافت می‌شود.
2. Project ID در Path با Request و Readiness Input مقایسه می‌شود.
3. Registry پیش‌فرض و `AlgorithmRunner` موجود به `ScientificExecutionOrchestrator` موجود متصل می‌شوند؛ Engine موازی ساخته نشده است.
4. Orchestrator همان Readiness، QA/QC، Comparability و Statistics موجود Phase A/B/C را اجرا می‌کند.
5. در حالت `BLOCKED`، Runner اجرا نمی‌شود و Result موفق ساخته نمی‌شود.
6. در حالت `READY_WITH_LIMITATIONS`، Result با Warning و Limitation حفظ‌شده تولید می‌شود.
7. Execution، Context، Trace، Result و Evidence Reference از هم قابل تفکیک هستند.
8. `result_id` مستقل است؛ Re-run نباید Result قبلی را overwrite کند.
9. Scientific Review Event جدا از Result و به‌صورت Append-only ذخیره می‌شود.

## Endpointهای اضافه‌شده

Base path:

```text
/api/v1/projects/{project_id}/scientific
```

- `POST /analysis-requests`
- `POST /executions`
- `GET /executions`
- `GET /executions/{execution_id}`
- `GET /executions/{execution_id}/result`
- `GET /executions/{execution_id}/trace`
- `GET /executions/{execution_id}/evidence`
- `POST /evidence-references`
- `GET /executions/{execution_id}/reviews`
- `POST /executions/{execution_id}/reviews`

Endpointها فقط Router محلی هستند و تا زمان اجرای Migration رسمی، ادعای اتصال Runtime موفق به جداول Phase D ندارند.

## نتایج تست و اعتبارسنجی

### Python Full Regression

فرمان اجراشده:

```bash
cd services/api
PYTHONPATH=. python3 -m unittest discover -s tests -p 'test_*.py'
```

نتیجه:

```text
Ran 270 tests in 0.042s
OK
```

**270/270 PASS**

این مجموعه شامل Regression مربوط به Phase A، Phase B، Phase C و تست‌های Phase D است.

### TypeScript Validation

فرمان:

```bash
cd apps/web
npx tsc --noEmit -p tsconfig.json
```

نتیجه: **PASS** — بدون خطای TypeScript.

### Next.js Production Build

فرمان:

```bash
cd apps/web
npm run build
```

نتیجه: **PASS** — Build تولیدی Next.js 14 با موفقیت تکمیل شد؛ صفحات Static و Dynamic بدون خطای Compile یا Type Check تولید شدند.

### Python Compile و Import

فرمان شامل Compile و Import `main` و Router بود:

```bash
PYTHONPATH=. python3 -m py_compile \
  app/routers/scientific_execution.py \
  app/main.py \
  app/scientific_analysis/persistence.py

PYTHONPATH=. python3 -c \
  "import app.main; import app.routers.scientific_execution; print('IMPORT OK')"
```

نتیجه:

```text
IMPORT OK
```

## وضعیت امنیت و Project Isolation

- Bearer Token و Supabase Client از سازوکار موجود پروژه استفاده می‌کنند.
- Router سیستم Authorization دوم ایجاد نمی‌کند.
- Request، Readiness Input، Evidence Reference و Review Event باید با Project Path منطبق باشند.
- Readهای Execution، Result، Trace، Evidence و Review با `project_id` فیلتر می‌شوند.
- پاسخ عدم وجود Execution یا Result، `404` امن و بدون افشای اطلاعات پروژه دیگر است.
- خطاهای PostgREST/Supabase از `app/core/supabase_errors.py` و `execute_or_http` ترجمه می‌شوند.
- Synthetic data در تست‌ها استفاده شده و داده واقعی آزمایشگاهی یا معدنی وارد نشده است.

## Migration و Runtime Database

فایل زیر فقط Draft است:

```text
docs/SCIENTIFIC_EXECUTION_MIGRATION_DRAFT.sql
```

و صراحتاً با وضعیت زیر علامت‌گذاری شده است:

```text
DRAFT / NOT FOR EXECUTION
```

Migration، RLS Policy، Trigger، RPC، PostgreSQL، pgTAP و Supabase Runtime در این Phase اجرا نشده‌اند. بنابراین موارد زیر **NOT RUN** هستند و PASS اعلام نمی‌شوند:

- اجرای واقعی Migration
- اعتبارسنجی واقعی PostgreSQL Constraintها
- تست RLS با JWT و دو Session
- تست RPC و Triggerهای SECURITY DEFINER
- تست Runtime واقعی Supabase/PostgREST
- End-to-End با Database واقعی

ابزارهای `psql`، `pg_prove`، `supabase` و `docker` در محیط موجود نبودند.

## محدودیت Transaction

`persist_outcome` Insertهای Execution، Context، Trace، Result و Evidence را از طریق چند درخواست PostgREST انجام می‌دهد. در صورت شکست یک Insert، `execute_or_http` خطا را متوقف و به HTTP Error امن ترجمه می‌کند؛ اما Insertهای قبلی به‌صورت خودکار Rollback نمی‌شوند.

این موضوع در Draft و Persistence Design ثبت شده است. راه‌حل Production باید یک RPC یا سازوکار رسمی Database Transaction باشد که درج Execution، Context، Trace و Result را اتمیک کند. تا قبل از طراحی، Review و تأیید جداگانه آن RPC، این Repository نباید به‌عنوان تراکنش اتمیک Production معرفی شود.

## موارد خارج از محدوده و انجام‌نشده

- هیچ Migration یا Schema Change اجرا نشده است.
- هیچ داده یا Configuration در Supabase تغییر نکرده است.
- هیچ Commit، Push، Branch، PR یا Merge انجام نشده است.
- هیچ Worker، Queue یا Deployment واقعی ایجاد نشده است.
- Prospectivity، Economic Scoring، Reserve، Resource Estimate و Economic Engine دست‌نخورده و خارج از محدوده هستند.
- هیچ Threshold علمی عمومی و بدون منبع hardcode نشده است.

## Acceptance Assessment

| معیار | وضعیت |
|---|---|
| Persistence mapping محلی | IMPLEMENTED AND TESTED |
| جدایی Execution و Result | IMPLEMENTED AND TESTED |
| Result ID مستقل | IMPLEMENTED AND TESTED |
| Router و Registration | IMPLEMENTED AND TESTED |
| Project Isolation در کد | IMPLEMENTED AND TESTED |
| استفاده از Authentication موجود | IMPLEMENTED AND TESTED در سطح کد/Mock |
| ترجمه خطاهای Supabase | IMPLEMENTED؛ Runtime واقعی NOT RUN |
| RLS، Trigger، Constraint و RPC | IMPLEMENTED AS DRAFT DESIGN؛ NOT RUNTIME VERIFIED |
| تراکنش اتمیک Persistence | INCOMPLETE؛ نیازمند RPC رسمی آینده |
| تست PostgreSQL/Supabase واقعی | NOT RUN |
| TypeScript Validation | IMPLEMENTED AND TESTED |
| Next.js Production Build | IMPLEMENTED AND TESTED |

## نتیجه نهایی

**COMPLETE WITH LIMITATIONS**

Phase D از نظر پیاده‌سازی محلی، اتصال Orchestrator به API، Mapping Persistence، Contractها و Regression کد تکمیل و تست شده است. وضعیت `COMPLETE` اعلام نمی‌شود، چون Migration و Runtime Database عمداً اجرا نشده‌اند و Persistence فعلی چند Insert مستقل و غیراتمیک دارد.

هیچ اقدامی روی GitHub یا Supabase انجام نشده و برای هرگونه اجرای Migration، تغییر Schema/Data، ساخت RPC، Commit یا Push، تأیید صریح جداگانه Product Owner لازم است.
