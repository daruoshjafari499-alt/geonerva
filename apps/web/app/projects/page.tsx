"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { createClient } from "@/lib/supabase";

type ProjectStage =
  | "prospect"
  | "reconnaissance"
  | "geological_evidence"
  | "exploration_target"
  | "drill_target"
  | "mineralized_body_model"
  | "resource_definition"
  | "mining_study"
  | "development_decision";

type Project = {
  id: string;
  organization_id: string;
  jurisdiction_id: string | null;
  name: string;
  description: string | null;
  stage: ProjectStage;
  created_at: string;
  updated_at: string;
};

const STAGES: Array<{ value: ProjectStage; label: string }> = [
  { value: "prospect", label: "چشم‌انداز اولیه" },
  { value: "reconnaissance", label: "پی‌جویی" },
  { value: "geological_evidence", label: "شواهد زمین‌شناسی" },
  { value: "exploration_target", label: "هدف اکتشافی" },
  { value: "drill_target", label: "هدف حفاری" },
  { value: "mineralized_body_model", label: "مدل‌سازی زون کانه‌دار" },
  { value: "resource_definition", label: "تعریف منبع" },
  { value: "mining_study", label: "مطالعات معدن‌کاری" },
  { value: "development_decision", label: "تصمیم توسعه" },
];

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "";

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [organizationId, setOrganizationId] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [stage, setStage] = useState<ProjectStage>("prospect");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function request(path: string, init?: RequestInit) {
    const supabase = createClient();
    const { data } = await supabase.auth.getSession();
    if (!data.session) throw new Error("برای مدیریت پروژه ابتدا وارد حساب کاربری شوید.");
    const response = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: {
        Authorization: `Bearer ${data.session.access_token}`,
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...(init?.headers ?? {}),
      },
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail ?? `خطای سرویس (${response.status})`);
    return payload;
  }

  async function refresh() {
    setLoading(true);
    setError("");
    try {
      const payload = await request("/api/v1/projects?limit=50&offset=0");
      setProjects((payload.projects as Project[]) ?? []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "دریافت پروژه‌ها ناموفق بود.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refresh();
    // The Supabase client is stable for this page.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function startEdit(project: Project) {
    setEditingId(project.id);
    setName(project.name);
    setDescription(project.description ?? "");
    setStage(project.stage);
    setMessage("");
    setError("");
  }

  function resetForm() {
    setEditingId(null);
    setName("");
    setDescription("");
    setStage("prospect");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setMessage("");
    setError("");
    try {
      if (editingId) {
        await request(`/api/v1/projects/${editingId}`, {
          method: "PATCH",
          body: JSON.stringify({ name, description: description || null, stage }),
        });
        setMessage("مشخصات پروژه ذخیره شد.");
      } else {
        if (!organizationId.trim()) throw new Error("شناسه سازمان برای ایجاد پروژه لازم است.");
        await request("/api/v1/projects", {
          method: "POST",
          body: JSON.stringify({
            organization_id: organizationId.trim(),
            name,
            description: description || null,
            stage,
          }),
        });
        setMessage("پروژه ایجاد شد.");
      }
      resetForm();
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "ذخیره پروژه ناموفق بود.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main dir="rtl" style={styles.page}>
      <header style={styles.header}>
        <div>
          <Link href="/" style={styles.backLink}>بازگشت به خانه</Link>
          <p style={styles.eyebrow}>GEONERVA / PROJECT MANAGEMENT</p>
          <h1 style={styles.title}>پروژه‌های معدنی</h1>
          <p style={styles.subtitle}>هر پروژه، یک فضای کاری قابل ردیابی برای داده، شواهد و تحلیل علمی.</p>
        </div>
        <div style={styles.headerBadge}>محیط محلی · داده واقعی سیستم</div>
      </header>

      <div style={styles.layout}>
        <section style={styles.panel}>
          <div style={styles.panelHeading}>
            <div>
              <p style={styles.sectionKicker}>{editingId ? "ویرایش مشخصات" : "پروژه جدید"}</p>
              <h2 style={styles.panelTitle}>{editingId ? "به‌روزرسانی پروژه" : "ایجاد پروژه"}</h2>
            </div>
            {editingId && <button type="button" onClick={resetForm} style={styles.ghostButton}>لغو ویرایش</button>}
          </div>
          <form onSubmit={submit} style={styles.form}>
            {!editingId && (
              <label style={styles.label}>
                شناسه سازمان
                <input value={organizationId} onChange={(e) => setOrganizationId(e.target.value)} placeholder="UUID سازمان موجود" required style={styles.input} />
                <span style={styles.hint}>مالکیت پروژه و افزودن مالک با حساب احراز‌شده در Database انجام می‌شود.</span>
              </label>
            )}
            <label style={styles.label}>
              نام پروژه
              <input value={name} onChange={(e) => setName(e.target.value)} placeholder="مثلاً محدوده مس شمالی" required minLength={1} style={styles.input} />
            </label>
            <label style={styles.label}>
              توضیح
              <textarea value={description} onChange={(e) => setDescription(e.target.value)} placeholder="توضیح کوتاه و قابل ردیابی پروژه" rows={4} style={{ ...styles.input, resize: "vertical" }} />
            </label>
            <label style={styles.label}>
              مرحله پروژه
              <select value={stage} onChange={(e) => setStage(e.target.value as ProjectStage)} style={styles.input}>
                {STAGES.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
              </select>
            </label>
            {message && <div style={styles.success}>{message}</div>}
            {error && <div style={styles.error}>{error}</div>}
            <button type="submit" disabled={saving} style={styles.primaryButton}>{saving ? "در حال ذخیره..." : editingId ? "ذخیره تغییرات" : "ایجاد پروژه"}</button>
          </form>
        </section>

        <section>
          <div style={styles.listHeader}>
            <div>
              <p style={styles.sectionKicker}>فضای کاری شما</p>
              <h2 style={styles.panelTitle}>پروژه‌های قابل مشاهده</h2>
            </div>
            <button type="button" onClick={() => void refresh()} style={styles.ghostButton}>به‌روزرسانی</button>
          </div>
          {loading ? <div style={styles.empty}>در حال دریافت پروژه‌ها از API...</div> : projects.length === 0 ? <div style={styles.empty}>هنوز پروژه‌ای برای حساب شما قابل مشاهده نیست.</div> : (
            <div style={styles.cards}>
              {projects.map((project) => (
                <article key={project.id} style={styles.card}>
                  <div style={styles.cardTop}><span style={styles.stageChip}>{STAGES.find((item) => item.value === project.stage)?.label ?? project.stage}</span><span style={styles.projectId}>{project.id.slice(0, 8)}…</span></div>
                  <h3 style={styles.cardTitle}>{project.name}</h3>
                  <p style={styles.cardDescription}>{project.description || "برای این پروژه توضیحی ثبت نشده است."}</p>
                  <div style={styles.meta}><span>ایجاد: {new Date(project.created_at).toLocaleDateString("fa-IR")}</span><span>محدوده قضایی: {project.jurisdiction_id ? "ثبت شده" : "ثبت نشده"}</span></div>
                  <div style={styles.actions}>
                    <Link href={`/projects/${project.id}`} style={styles.primaryLink}>Dashboard</Link>
                    <Link href={`/projects/${project.id}/data`} style={styles.primaryLink}>ورود به داده‌ها</Link>
                    <Link href={`/projects/${project.id}/targets`} style={styles.secondaryLink}>اهداف</Link>
                    <button type="button" onClick={() => startEdit(project)} style={styles.secondaryButton}>ویرایش</button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>
    </main>
  );
}

const styles: Record<string, React.CSSProperties> = {
  page: { minHeight: "100vh", background: "#f4f6f5", color: "#182422", padding: "32px clamp(18px, 5vw, 76px)", fontFamily: "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" },
  header: { maxWidth: 1240, margin: "0 auto 34px", display: "flex", justifyContent: "space-between", gap: 24, alignItems: "flex-end", borderBottom: "1px solid #d9e2de", paddingBottom: 26 },
  backLink: { color: "#21685b", textDecoration: "none", fontSize: 14 },
  eyebrow: { color: "#8b6b32", fontSize: 11, letterSpacing: "0.16em", margin: "18px 0 8px", direction: "ltr", textAlign: "right" },
  title: { fontSize: "clamp(30px, 4vw, 48px)", lineHeight: 1.1, margin: 0, letterSpacing: "-0.04em" },
  subtitle: { color: "#62716c", fontSize: 16, margin: "12px 0 0", maxWidth: 600 },
  headerBadge: { border: "1px solid #c7d9d1", color: "#21685b", borderRadius: 999, padding: "9px 14px", fontSize: 12, whiteSpace: "nowrap" },
  layout: { maxWidth: 1240, margin: "0 auto", display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 320px), 1fr))", gap: 28, alignItems: "start" },
  panel: { background: "#ffffff", border: "1px solid #dce7e2", borderRadius: 18, padding: 24, boxShadow: "0 12px 35px rgba(26, 58, 49, 0.05)" },
  panelHeading: { display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12 },
  listHeader: { display: "flex", justifyContent: "space-between", alignItems: "flex-end", marginBottom: 14 },
  sectionKicker: { color: "#8b6b32", fontSize: 12, fontWeight: 700, margin: "0 0 5px" },
  panelTitle: { fontSize: 23, margin: 0, letterSpacing: "-0.025em" },
  form: { display: "grid", gap: 15, marginTop: 24 },
  label: { display: "grid", gap: 7, fontSize: 13, fontWeight: 700 },
  input: { width: "100%", boxSizing: "border-box", border: "1px solid #cbdad4", borderRadius: 10, padding: "11px 12px", font: "inherit", color: "#182422", background: "#fbfdfc" },
  hint: { fontSize: 11, fontWeight: 400, color: "#71817b", lineHeight: 1.6 },
  primaryButton: { border: 0, borderRadius: 10, padding: "12px 16px", background: "#21685b", color: "white", fontWeight: 700, cursor: "pointer" },
  ghostButton: { border: "1px solid #c7d9d1", borderRadius: 9, padding: "8px 11px", background: "white", color: "#21685b", cursor: "pointer", whiteSpace: "nowrap" },
  success: { background: "#e7f4ed", color: "#236346", borderRadius: 9, padding: 10, fontSize: 13 },
  error: { background: "#fff0ed", color: "#9b3b2f", borderRadius: 9, padding: 10, fontSize: 13, lineHeight: 1.6 },
  empty: { border: "1px dashed #bdcec6", borderRadius: 15, padding: "40px 22px", color: "#687873", background: "rgba(255,255,255,0.6)", textAlign: "center" },
  cards: { display: "grid", gap: 14 },
  card: { background: "#ffffff", border: "1px solid #dce7e2", borderRadius: 15, padding: 20, boxShadow: "0 8px 25px rgba(26, 58, 49, 0.04)" },
  cardTop: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 },
  stageChip: { display: "inline-flex", borderRadius: 999, padding: "5px 9px", background: "#e4f0eb", color: "#21685b", fontSize: 11, fontWeight: 700 },
  projectId: { color: "#9aa8a2", fontSize: 11, direction: "ltr" },
  cardTitle: { fontSize: 21, margin: "18px 0 7px" },
  cardDescription: { color: "#64746e", lineHeight: 1.7, margin: 0, fontSize: 14 },
  meta: { display: "flex", flexWrap: "wrap", gap: 12, color: "#87948f", fontSize: 11, marginTop: 16 },
  actions: { display: "flex", flexWrap: "wrap", gap: 8, marginTop: 18, alignItems: "center" },
  primaryLink: { background: "#21685b", color: "white", borderRadius: 8, padding: "8px 11px", textDecoration: "none", fontSize: 12, fontWeight: 700 },
  secondaryLink: { color: "#21685b", border: "1px solid #c7d9d1", borderRadius: 8, padding: "7px 10px", textDecoration: "none", fontSize: 12 },
  secondaryButton: { color: "#21685b", border: "1px solid #c7d9d1", borderRadius: 8, padding: "7px 10px", background: "white", cursor: "pointer", fontSize: 12 },
};
