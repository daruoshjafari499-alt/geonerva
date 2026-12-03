# GeoNerva — Sprint 5 Part 2
## Project Management — Local Progress Report

**Status: IMPLEMENTED LOCALLY — RUNTIME DATABASE VERIFICATION PENDING**

**Repository status:** This is the Project Management milestone report. The historical test count remains identifiable below; the current consolidated Sprint 1–5 regression is **301/301 PASS**, and the repository was subsequently committed and pushed to the official GeoNerva `main` branch. No Supabase change was made.

بخش اول Sprint 5 Part 2 به‌صورت افزایشی پیاده‌سازی شد. قابلیت‌های موجود بازنویسی نشدند و Project Management روی جدول‌ها و احراز هویت فعلی پروژه بنا شده است.

## قابلیت‌های پیاده‌سازی‌شده

Router موجود `projects` از حالت فقط‌خواندنی خارج شد و قراردادهای زیر را دارد:

- `GET /api/v1/projects?limit=&offset=` برای فهرست bounded پروژه‌های قابل مشاهده تحت RLS
- `GET /api/v1/projects/{project_id}` برای جزئیات یک پروژه
- `POST /api/v1/projects` برای ایجاد پروژه از طریق RPC مالکیت‌محور
- `PATCH /api/v1/projects/{project_id}` برای ویرایش مشخصات موجود پروژه از طریق RPC مالکیت‌محور

API هرگز `user_id` یا `created_by` را از کلاینت قبول نمی‌کند. RPC آینده باید `auth.uid()` را از JWT دریافت کند، عضویت سازمان و نقش کاربر را کنترل کند و ایجاد Project و Project Member را اتمیک انجام دهد.

صفحه جدید `/projects` نیز اضافه شد و قابلیت‌های زیر را دارد:

- دریافت فهرست پروژه‌ها از API واقعی
- ایجاد پروژه با نام، توضیح، مرحله و سازمان
- ویرایش پروژه موجود
- ورود به مسیر واقعی داده‌ها و اهداف هر پروژه
- نمایش وضعیت بارگذاری، موفقیت و خطای سرویس
- RTL فارسی و Layout واکنش‌گرا برای موبایل و دسکتاپ
- عدم نمایش آمار یا پروژه ساختگی

فیلدهای «نوع ماده معدنی» و «موقعیت» در Schema فعلی `projects` وجود ندارند؛ بنابراین به‌صورت جعلی ذخیره یا نمایش داده نشده‌اند. قرارداد Migration آینده برای تکمیل این بخش فقط به‌صورت Draft مستند شده است.

## فایل‌های ایجاد یا اصلاح‌شده

- `services/api/app/routers/projects.py`
- `services/api/tests/test_project_management.py`
- `apps/web/app/projects/page.tsx`
- `apps/web/app/page.tsx`
- `apps/web/public/manus-routes.json`
- `docs/SPRINT5_PART2_PROJECT_MANAGEMENT_MIGRATION_DRAFT.sql`
- `plan.md`
- `TODO.md`

## تست‌ها

### Backend Project Management

```text
Ran 6 tests
OK
```

### Full Python Regression at this milestone

```text
Ran 276 tests in 0.044s at the Project Management milestone
OK
```

### TypeScript

```text
npx tsc --noEmit -p tsconfig.json
PASS
```

### Next.js Build

```text
npm run build
PASS
```

Build پس از اصلاح ساخت Supabase Client فقط هنگام تعامل مرورگر، همه مسیرها را با موفقیت تولید کرد و مسیر `/projects` نیز در خروجی قرار گرفت.

### Compile / Import / Route Manifest

- Backend Compile: PASS
- FastAPI Import: PASS
- `manus-routes.json` JSON validation: PASS

## محدودیت Runtime

RPCهای `create_project` و `update_project` هنوز در Supabase اجرا نشده‌اند، چون Migration/RPC بدون تأیید Product Owner ممنوع است. بنابراین در محیطی که این RPCها نصب نشده باشند، Backend باید خطای امن `503` مربوط به قابلیت نصب‌نشده را برگرداند و UI آن را به‌عنوان موفقیت نمایش نمی‌دهد.

این بخش از نظر کد و تست Mock محلی معتبر است، اما ایجاد و ویرایش واقعی پروژه تا نصب و تست رسمی RPC، RLS و Policyهای مربوطه **RUNTIME VERIFIED نیست**.

## وضعیت امنیت

- از Supabase Client و Bearer JWT موجود استفاده شده است.
- Authorization دوم در FastAPI ساخته نشده است.
- فهرست و جزئیات پروژه با RLS موجود خوانده می‌شوند.
- ایجاد و ویرایش به RPCهای `auth.uid()`-aware واگذار شده‌اند.
- Service Role استفاده نشده است.
- هیچ داده واقعی یا حساس در تست‌ها وارد نشده است.

## وضعیت محیط‌های خارج از Sandbox

هیچ Migration، Schema Change یا Data Change در Supabase انجام نشد. عبارت تاریخیِ «هیچ Commit یا Push انجام نشد» مربوط به زمان تهیه این گزارش است؛ پس از آن Commit تثبیت Sprint 1–5 و Commit جداگانه مستندات روی `main` ثبت و Push شده‌اند. هیچ Branch، Pull Request، Merge یا Deploy انجام نشده است.

## نتیجه بخش اول

Project Management از نظر پیاده‌سازی محلی و قراردادهای API/UI آماده ادامه مسیر است، اما تا نصب Migration/RPC و اجرای تست واقعی RLS، وضعیت آن `IMPLEMENTED LOCALLY — RUNTIME DATABASE VERIFICATION PENDING` باقی می‌ماند. برای وضعیت فعلی مجموعه تست‌ها، به regression نهایی **301/301 PASS** در گزارش Section 6 مراجعه شود.

گام بعدی طبق ترتیب Sprint، اتصال و تکمیل Dataset & Data Ingestion است؛ با حفظ Upload → Validation → Mapping → Review → Materialization و بدون بازنویسی موتورهای موجود.
