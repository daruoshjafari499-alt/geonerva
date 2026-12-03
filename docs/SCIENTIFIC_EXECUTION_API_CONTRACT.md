# GeoNerva — Scientific Execution API Contract

**Status: DESIGN ONLY / NO ROUTER IMPLEMENTED**

این سند قرارداد اتصال آینده API به Orchestrator محلی است. در Phase C هیچ FastAPI Router، Worker یا Queue ساخته نشده است.

## Create Analysis Request

`POST /api/v1/projects/{project_id}/scientific/analysis-requests`

Request باید شامل `interface_name`، `interface_version`، `request_id`، `observation_set_id`، `algorithm_id`، `algorithm_version`، `input_manifest` و `parameters` باشد. `request_id` برای idempotency ورودی است، اما اجرای مجدد همیشه Execution ID جدید می‌گیرد.

## Validate Analysis Request

`POST /api/v1/projects/{project_id}/scientific/analysis-requests/{request_id}/validate`

Response پیشنهادی: `valid`، `readiness_status`، warnings، limitations، blocking_reasons و hash summary.

## Start Scientific Execution

`POST /api/v1/projects/{project_id}/scientific/executions`

Response پیشنهادی: `202` با `execution_id`، `context_id` و status اولیه. اگر Readiness برابر `BLOCKED` باشد، Execution با status `blocked` ثبت می‌شود و Result ساخته نمی‌شود.

## Status و Trace

- `GET /scientific/executions/{execution_id}`
- `GET /scientific/executions/{execution_id}/trace`

Trace فقط شامل Reference، Version، Warning، Limitation و زمان‌هاست و نباید Secret یا Credential داشته باشد.

## Result و History

- `GET /scientific/executions/{execution_id}/result`
- `GET /scientific/executions/history`

Result فقط وقتی قابل دریافت موفق است که Execution نتیجه موفق یا محدودشده داشته باشد. تاریخچه append-only است.

## Re-run

`POST /scientific/executions/{execution_id}/rerun`

بدنه باید نوع Re-run را مشخص کند: `same_configuration` یا `changed_configuration`. هر دو نوع Execution ID جدید تولید می‌کنند و Execution قبلی را overwrite نمی‌کنند.

## Evidence Reference

`POST /scientific/evidence-references`

این Contract باید `evidence_id` موجود، `evidence_version`، `target_type`، `target_id`، `relation` و `reason` را دریافت کند. ایجاد Evidence عمومی جدید در این Contract مجاز نیست.

## Scientific Review

`POST /scientific/reviews`

تصمیم‌ها: `ACCEPT`، `REJECT`، `REQUEST_REVISION`، `NEEDS_MORE_DATA`. Review Event append-only است و برای اصلاح تصمیم قبلی باید Event جدید با `supersedes_review_event_id` ثبت شود. Review هرگز Result یا Execution را mutate نمی‌کند.

## خطاهای قراردادی

- `400`: Contract یا Version نامعتبر
- `403`: Project authorization failure
- `404`: Reference پیدا نشد
- `409`: Idempotency یا lineage conflict
- `422`: Hash، Rule Set یا Input Manifest ناسازگار
- `423`: Scientific Readiness مسدودکننده
- `500`: خطای اجرای الگوریتم؛ بدون ساخت Result جعلی

## Authorization و Isolation

تمام Requestها project-scoped هستند. API آینده باید authorization را به RLS بسپارد و برای دفاع در عمق، project match را در Domain و Database Trigger کنترل کند. این سند به‌تنهایی مجوز ساخت Endpoint یا تغییر Supabase نیست.
