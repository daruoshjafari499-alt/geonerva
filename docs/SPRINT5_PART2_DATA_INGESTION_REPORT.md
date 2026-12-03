# GeoNerva — Sprint 5 Part 2 / Section 2
## Dataset & Data Ingestion — Local Implementation Report

**Status: IMPLEMENTED LOCALLY — RUNTIME DATABASE VERIFICATION PENDING**

**Repository status:** This is the Data Ingestion milestone report. Its historical test count is retained below for traceability; the consolidated Sprint 1–5 regression later reached **301/301 PASS** and the repository was subsequently committed and pushed to the official GeoNerva `main` branch. No Supabase change was made.

بخش Dataset & Data Ingestion با استفاده از موتورهای موجود Sprintهای قبلی تکمیل شد. مسیر اصلی اکنون چنین است:

```text
Upload → File Registration → Validation → Mapping → Review → Materialization → Dataset Availability
```

هیچ Migration، RPC یا تغییر Supabase اجرا نشده است.

## قابلیت‌های پیاده‌سازی‌شده

### Upload و File Registration

زیرساخت موجود Upload حفظ شد و صفحه Data Management از همان APIهای واقعی استفاده می‌کند. فایل اصلی بدون تغییر در Storage ثبت می‌شود، Hash آن محاسبه می‌گردد و Metadata فایل در جدول مربوطه ذخیره می‌شود. ثبت دوباره فایل با Hash یکسان به‌صورت informational duplicate مدیریت می‌شود و رکورد جدید غیرضروری ایجاد نمی‌کند.

یک نقص واقعی نیز اصلاح شد: نام فایل ورودی مستقیماً در Storage Path استفاده می‌شد. اکنون اجزای مسیر از نام فایل حذف می‌شوند و نام اصلی فقط در Metadata حفظ می‌شود؛ بنابراین ورودی‌هایی مانند `../../secret.csv` نمی‌توانند مسیر Storage را تغییر دهند.

### Validation

موتور موجود `run_dataset_validation` بدون بازپیاده‌سازی استفاده می‌شود. برای CSV/XLSX/XLS، Parser و Validation ساختاری، Data Quality، تشخیص احتمالی Assay/Drillhole و هشدارهای مکانی به کار می‌روند. داده خام تغییر نمی‌کند و مقادیر خالی یا نامعتبر به‌صورت بی‌صدا حذف نمی‌شوند.

### Mapping و Review

APIهای موجود Mapping و Preview/Review حفظ شدند. UI از Preview شامل نمونه مقادیر، Mapping پیشنهادی، وضعیت مؤثر Review و تاریخچه Review استفاده می‌کند. Mapping مبهم تا انتخاب صریح Canonical Field قابل تأیید نیست و Review به‌صورت Event ثبت می‌شود.

### Materialization

موتور pure موجود `app.canonical.engine.materialize` به Router جدید متصل شد؛ Engine دوباره‌پیاده‌سازی نشده است. Endpointهای جدید:

```text
GET  /api/v1/projects/{project_id}/datasets/{dataset_id}/status
POST /api/v1/projects/{project_id}/datasets/{dataset_id}/materialize
```

Materialization فقط Mappingهایی را مصرف می‌کند که وضعیت مؤثر آن‌ها `approved` است. Mappingهای pending/rejected وارد Canonical نمی‌شوند. برای هر تلاش، `canonical_materialization_runs` با وضعیت واقعی `running`، `completed` یا `failed` ثبت می‌شود. اگر برای همان Dataset یک Run موفق قبلی وجود داشته باشد، درخواست بعدی با پاسخ `idempotent: true` همان Run را برمی‌گرداند و داده Canonical تکراری ایجاد نمی‌کند.

مقادیر Qualified، BDL، ND و censoring با `value_raw` حفظ می‌شوند؛ مقدار Qualified هرگز به عدد قطعی تبدیل نمی‌شود و `value_numeric` برای آن NULL می‌ماند. CRS نیز حدس زده نمی‌شود و در صورت نبود آن وضعیت `crs_missing` ثبت می‌شود.

### UI Data Management

صفحه موجود `/projects/{projectId}/data` تکمیل شد و اکنون:

- وضعیت واقعی Dataset را از API می‌خواند؛
- زنجیره ثبت فایل، Validation، Mapping و Materialization را نمایش می‌دهد؛
- خطای سرویس را به‌عنوان خطا نمایش می‌دهد، نه موفقیت ساختگی؛
- دکمه Materialization را فقط پس از جریان Review ارائه می‌کند؛
- از مسیرهای واقعی Upload، Validation، Mapping، Preview و Review استفاده می‌کند؛
- برای CSV، XLSX و XLS توضیح دقیق پشتیبانی فعلی را نمایش می‌دهد؛
- عدم پشتیبانی فعلی KML/KMZ، GeoJSON، SHP و GPKG را صریح اعلام می‌کند.

## فرمت‌های واقعاً پشتیبانی‌شده

بر اساس پیاده‌سازی موجود:

| گروه | فرمت‌های پشتیبانی‌شده فعلی |
|---|---|
| Dataset تبولار | CSV، XLSX، XLS |
| Document | PDF، DOCX، DOC، TXT |
| Image/Document artifact | JPG، JPEG، PNG، TIF، TIFF |
| KML/KMZ | پشتیبانی نشده |
| GeoJSON | پشتیبانی نشده در Upload Dataset فعلی |
| SHP | پشتیبانی نشده |
| GPKG | پشتیبانی نشده |

برای Document و Image در حال حاضر File Registration و File-level Validation وجود دارد؛ Parsing ساختاری و Materialization آن‌ها در این بخش انجام نمی‌شود.

## فایل‌های ایجاد یا اصلاح‌شده

- `services/api/app/routers/canonical.py` — Router جدید Status و Materialization
- `services/api/app/routers/ingestion.py` — ایمن‌سازی Storage Filename
- `services/api/app/main.py` — ثبت Canonical Router
- `services/api/tests/test_dataset_ingestion_phase2.py`
- `services/api/tests/test_ingestion_safety.py`
- `apps/web/app/projects/[projectId]/data/page.tsx` — نمایش Pipeline و Materialization
- `docs/SPRINT5_PART2_DATA_INGESTION_REPORT.md`

## APIهای استفاده‌شده یا اضافه‌شده

APIهای موجود که حفظ و استفاده شدند:

```text
GET  /api/v1/projects/{project_id}/documents
GET  /api/v1/projects/{project_id}/datasets
POST /api/v1/projects/{project_id}/documents
POST /api/v1/projects/{project_id}/datasets
POST /api/v1/projects/{project_id}/datasets/{dataset_id}/validate
GET  /api/v1/projects/{project_id}/validation-runs/{run_id}
GET  /api/v1/projects/{project_id}/validation-runs/{run_id}/results
POST /api/v1/projects/{project_id}/datasets/{dataset_id}/map
GET  /api/v1/projects/{project_id}/schema-mapping-runs/{run_id}/preview
POST /api/v1/projects/{project_id}/schema-mapping-results/{result_id}/review
```

APIهای جدید:

```text
GET  /api/v1/projects/{project_id}/datasets/{dataset_id}/status
POST /api/v1/projects/{project_id}/datasets/{dataset_id}/materialize
```

همه مسیرها project-scoped هستند و از Authentication/JWT موجود استفاده می‌کنند.

## تست‌های اجراشده

### Full Python Regression at this milestone

```text
Ran 281 tests in 0.042s
OK
```

**281/281 PASS at the Data Ingestion milestone.** The latest consolidated regression after Section 6 is **301/301 PASS**; this later result supersedes the milestone count for current repository status.

این عدد شامل Regression قبلی، Canonical Materialization، Validation، Mapping، Review، تست‌های Dataset Ingestion و تست ایمنی Storage Filename است.

### TypeScript Validation

```text
npx tsc --noEmit -p tsconfig.json
PASS
```

### Next.js Production Build

```text
npm run build
PASS
```

مسیر `/projects/{projectId}/data` با موفقیت Build شد.

### Backend Compile / Import / Route Registration

```text
PASS
```

Materialization Router و مسیرهای Status/Materialize ثبت و Import شدند.

## موارد تست‌شده در سطح Synthetic/Pure

- CSV تبولار معتبر
- Excel/XLSX و XLS در Parser/Contract موجود
- Mapping مبهم و الزام Human Override
- Qualified value مانند `<0.01`
- BDL
- ND به‌عنوان مقدار Qualified/Unknown و نه عدد ساختگی
- حفظ `value_raw`
- عدم تولید `value_numeric` برای مقدار Qualified
- Mapping فقط از فهرست approved
- جلوگیری از Materialization Assay بدون sample_id
- ثبت Source Row Number و Provenance
- حذف اجزای مسیر از Storage Filename
- Project-scoped بودن مسیرهای جدید
- ثبت نشدن ادعای پشتیبانی برای فرمت‌های مکانی فاقد پیاده‌سازی

## موارد Runtime که اجرا نشده‌اند

به‌علت محدودیت صریح مجوز، این موارد اجرا نشدند و PASS اعلام نمی‌شوند:

- Upload واقعی به Supabase Storage
- Insert/Select واقعی در جداول `datasets` و `documents`
- اجرای واقعی Validation و Mapping روی Supabase
- اجرای واقعی Review با JWT و RLS
- اجرای واقعی Materialization در PostgreSQL
- تست RLS با دو Project و دو Session
- تست Constraint، Trigger و Append-only Canonical در Database
- تست Transaction/Atomicity بین Materialization Run و چند جدول Canonical

ابزارهای PostgreSQL/Supabase Runtime در محیط محلی موجود نیستند و هیچ Migration یا RPC جدیدی نصب نشده است.

## محدودیت‌های فعلی برای Laboratory Workflow

Laboratory Workflow می‌تواند از Canonical Materialization و مدل‌های موجود Phase A/B استفاده کند، اما استفاده واقعی به نصب بودن Migrationهای Canonical و وجود داده Materialized در Supabase وابسته است. علاوه بر آن، Materialization فعلی چند Insert مستقل دارد و در صورت شکست میانی، Transaction اتمیک Database ندارد؛ RPC تراکنشی آینده برای Production لازم است.

همچنین Documentهای PDF/Word در این بخش فقط ثبت و File-level Validation می‌شوند و استخراج نتایج آزمایشگاهی از آن‌ها هنوز فعال نیست. برای Laboratory Workflow، داده جدولی CSV/Excel مسیر کامل‌تری دارد.

## نتیجه

Dataset & Data Ingestion از نظر اتصال محلی UI، API، Validation، Mapping، Review و اتصال به Canonical Engine پیاده‌سازی و تست شده است؛ اما وضعیت نهایی آن:

```text
IMPLEMENTED LOCALLY — RUNTIME DATABASE VERIFICATION PENDING
```

هیچ تغییر Supabase، Migration، Schema، Data، PR، Merge یا Deploy انجام نشده است. وضعیت تاریخی این گزارش درباره Git مربوط به زمان تهیه آن است؛ پس از آن Commit تثبیت Sprint 1–5 و یک Commit جداگانه مستندات روی `main` ثبت و Push شده‌اند. بنابراین این گزارش نباید به‌عنوان ادعای «بدون Commit/Push» برای وضعیت فعلی Repository خوانده شود.
