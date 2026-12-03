# Scientific Rules — Sprint 5 / Part 1 / Phase B

## Scope

این سند فقط قواعد خالص محلی برای QA/QC، قابلیت مقایسه روش‌ها و Scientific Readiness را تعریف می‌کند. هیچ Threshold عمومی برای همه آنالیت‌ها، روش‌ها یا آزمایشگاه‌ها در کد Hardcode نشده است.

## QA/QC

CRM فقط زمانی Pass/Fail می‌شود که Reference Value، Unit سازگار و Tolerance صریح از Rule Set در دسترس باشد. Blank فقط با Detection Limit و Threshold صریح Rule Set ارزیابی می‌شود؛ صفر به‌معنای نبود آلودگی یا نبود داده نیست. Duplicate فقط وقتی RPD محاسبه می‌کند که دو مقدار عددی، Unit یکسان، بدون Qualifier و Tolerance صریح موجود باشد. Replicate به حداقل تعداد و CV صریح نیاز دارد. Batch اثر شکست را با Impact Scope محدود می‌کند و شکست یک کنترل را به کل Batch تعمیم نمی‌دهد.

## Comparability

پیش‌فرض همه مقایسه‌ها `not_assessed` است. Comparable فقط با Rule Set منتشرشده و اطلاعات کافی اعلام می‌شود. Method Pairهای ناسازگار فقط وقتی `not_comparable` می‌شوند که Rule Set صریح یا شواهد ثبت‌شده چنین تصمیمی بدهد. نام روش به‌تنهایی قاعده مقایسه نیست.

## Unit Normalization

تبدیل واحد فقط با Rule نسخه‌دار، منبع، نوع کمیت و factor صریح انجام می‌شود. مقدار خام، واحد خام و Provenance همیشه حفظ می‌شوند و تبدیل روش آزمایشگاهی را قابل‌مقایسه نمی‌کند.

## Scientific Readiness

Readiness سه وضعیت دارد: `ready`، `ready_with_limitations` و `blocked`. اطلاعات مفقود به‌تنهایی Block نیست؛ عدم وجود داده کافی برای قضاوت، `not_assessed` یا limitation ایجاد می‌کند. QA/QC Fail فقط مطابق Impact Scope و سیاست Algorithm تحلیل را Block می‌کند.

## Out of scope

این قواعد Prospectivity، Economic Scoring، Reserve/Resource یا تصمیم استخراج تولید نمی‌کنند.
