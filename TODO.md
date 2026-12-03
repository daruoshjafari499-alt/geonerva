# GeoNerva — Sprint 5 Part 2 TODO

## Project Management

- [ ] کاربر احراز‌شده بتواند پروژه‌های قابل مشاهده خود را از API واقعی دریافت کند؛ فهرست باید project-scoped، bounded و متکی بر RLS باشد.
- [ ] کاربر بتواند پروژه جدید را با نام، توضیح، مرحله و محدوده قضایی ثبت کند؛ مالکیت باید با `auth.uid()` و RPC/Database ثبت شود و API نباید Authorization دوم بسازد.
- [ ] کاربر بتواند مشخصات موجود پروژه را ویرایش کند؛ خطای نبود RPC یا نبود Migration نباید به‌صورت موفقیت نمایشی نمایش داده شود.
- [ ] کاربر بتواند وارد فضای اختصاصی هر پروژه شود و مسیرهای واقعی داده/اهداف را ببیند.
- [ ] رابط Project Management فارسی، RTL، واکنش‌گرا و دارای نمایش روشن وضعیت‌ها و خطاها باشد.
- [ ] هیچ فیلد معدنی/مکانی که در Schema فعلی وجود ندارد به‌صورت جعلی ذخیره یا نمایش داده نشود؛ Migration موردنیاز فقط Draft و منتظر تأیید بماند.

## Sprint flow remaining

- [ ] Dataset & Data Ingestion
- [ ] Laboratory Workflow — API و صفحه Workspace محلی پیاده‌سازی شوند؛ Observation Set از Dataset دارای Materialization موفق ساخته شود؛ Observation فقط به Canonical Sample و Canonical Assay Result همان پروژه متصل شود؛ مقدارهای Qualified/BDL حفظ شوند؛ Method Context و Process Test مستقل باقی بمانند؛ QA/QC، Comparability و Readiness فقط از موتورهای موجود و خروجی واقعی استفاده کنند؛ Migration و Runtime Database Verification تا تأیید Product Owner انجام نشود.
- [ ] Scientific Analysis Interface
- [ ] Project Dashboard
- [ ] Synthetic end-to-end flow
