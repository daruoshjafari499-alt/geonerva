import Link from "next/link";

export default function HomePage() {
  return (
    <main dir="rtl" style={{ maxWidth: 900, margin: "0 auto", padding: "3rem 2rem", fontFamily: "sans-serif" }}>
      <h1>GeoNerva</h1>
      <p>سامانه تصمیم‌یار علمی برای مدیریت داده‌ها، شواهد و اهداف اکتشافی معدن.</p>
      <p>نتایج سامانه باید همراه با شواهد و عدم‌قطعیت تفسیر شوند و به‌تنهایی اعلام ذخیره یا اقتصادی بودن معدن نیستند.</p>
      <nav style={{ display: "flex", gap: "1rem", marginTop: "2rem" }}>
        <Link href="/auth">ورود / ثبت‌نام</Link>
        <Link href="/projects">مدیریت پروژه‌ها</Link>
        <Link href="/projects/demo/targets">نمایش صفحه اهداف پروژه</Link>
        <Link href="/projects/demo/data">مدیریت داده‌ها</Link>
      </nav>
    </main>
  );
}
