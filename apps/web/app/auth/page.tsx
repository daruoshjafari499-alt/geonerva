"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { createClient } from "@/lib/supabase";

export default function AuthPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mode, setMode] = useState<"sign_in" | "sign_up">("sign_in");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const supabase = createClient();
    setBusy(true);
    setMessage("");
    const result = mode === "sign_in"
      ? await supabase.auth.signInWithPassword({ email, password })
      : await supabase.auth.signUp({ email, password });
    if (result.error) {
      setMessage(result.error.message);
    } else if (mode === "sign_up") {
      setMessage("ثبت‌نام انجام شد. اگر تأیید ایمیل فعال باشد، صندوق ورودی را بررسی کنید.");
    } else {
      router.push("/");
      router.refresh();
    }
    setBusy(false);
  }

  return (
    <main dir="rtl" style={{ maxWidth: 480, margin: "4rem auto", padding: "2rem", fontFamily: "sans-serif" }}>
      <h1>{mode === "sign_in" ? "ورود به GeoNerva" : "ایجاد حساب GeoNerva"}</h1>
      <p>GeoNerva ابزار تصمیم‌یار علمی است و جایگزین نظر مهندس زمین‌شناس نیست.</p>
      <form onSubmit={submit} style={{ display: "grid", gap: "0.8rem" }}>
        <label>ایمیل<input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} style={{ display: "block", width: "100%" }} /></label>
        <label>رمز عبور<input required minLength={6} type="password" value={password} onChange={(e) => setPassword(e.target.value)} style={{ display: "block", width: "100%" }} /></label>
        <button disabled={busy} type="submit">{busy ? "لطفاً صبر کنید..." : mode === "sign_in" ? "ورود" : "ثبت‌نام"}</button>
      </form>
      <button style={{ marginTop: "1rem" }} onClick={() => setMode(mode === "sign_in" ? "sign_up" : "sign_in")}>
        {mode === "sign_in" ? "حساب ندارید؟ ثبت‌نام کنید" : "حساب دارید؟ وارد شوید"}
      </button>
      {message && <p role="status">{message}</p>}
    </main>
  );
}
