"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { createClient } from "@/lib/supabase";

type SourceState<T> = { status: "loaded" | "empty" | "unavailable"; data?: T; error?: string };
type Project = { id: string; name: string; description: string | null; stage: string; jurisdiction_id: string | null; created_at: string; updated_at: string };
type Dataset = { id: string; file_name?: string; name?: string; format?: string; dataset_type?: string; created_at?: string };
type Lab = { counts: Record<string, number>; observation_sets: Record<string, unknown>[]; scientific_integrity?: Record<string, boolean> };
type Target = Record<string, unknown>;
type Execution = Record<string, unknown>;
type DatasetStatus = { dataset?: Dataset; validation?: Record<string, unknown>; mapping?: Record<string, unknown>; materialization?: Record<string, unknown> };

const API = process.env.NEXT_PUBLIC_API_URL ?? "";
const stageLabels: Record<string, string> = { prospect: "چشم‌انداز اولیه", reconnaissance: "پی‌جویی", geological_evidence: "شواهد زمین‌شناسی", exploration_target: "هدف اکتشافی", drill_target: "هدف حفاری", mineralized_body_model: "مدل‌سازی زون کانه‌دار", resource_definition: "تعریف منبع", mining_study: "مطالعات معدن‌کاری", development_decision: "تصمیم توسعه" };

export default function ProjectDashboard({ params }: { params: { projectId: string } }) {
  const supabase = createClient();
  const [project, setProject] = useState<SourceState<Project>>({ status: "unavailable" });
  const [datasets, setDatasets] = useState<SourceState<Dataset[]>>({ status: "unavailable" });
  const [datasetStatuses, setDatasetStatuses] = useState<SourceState<DatasetStatus[]>>({ status: "unavailable" });
  const [lab, setLab] = useState<SourceState<Lab>>({ status: "unavailable" });
  const [targets, setTargets] = useState<SourceState<Target[]>>({ status: "unavailable" });
  const [requests, setRequests] = useState<SourceState<Record<string, unknown>[]>>({ status: "unavailable" });
  const [executions, setExecutions] = useState<SourceState<Execution[]>>({ status: "unavailable" });
  const [error, setError] = useState("");

  async function api(path: string) {
    const session = (await supabase.auth.getSession()).data.session;
    if (!session) throw new Error("برای مشاهده Dashboard ابتدا وارد حساب کاربری شوید.");
    const response = await fetch(`${API}${path}`, { headers: { Authorization: `Bearer ${session.access_token}` } });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail ?? `خطای سرویس (${response.status})`);
    return payload;
  }
  async function loadSource<T>(loader: () => Promise<T>, empty: (value: T) => boolean): Promise<SourceState<T>> {
    try { const data = await loader(); return empty(data) ? { status: "empty", data } : { status: "loaded", data }; } catch (cause) { return { status: "unavailable", error: cause instanceof Error ? cause.message : "داده در دسترس نیست" }; }
  }
  async function refresh() {
    setError("");
    const [projectState, datasetsState, labState, targetState, requestState, executionState] = await Promise.all([
      loadSource(() => api(`/api/v1/projects/${params.projectId}`).then((p) => p.project as Project), () => false),
      loadSource(() => api(`/api/v1/projects/${params.projectId}/datasets`).then((p) => (p.datasets ?? p) as Dataset[]), (v) => v.length === 0),
      loadSource(() => api(`/api/v1/projects/${params.projectId}/laboratory/overview`), () => false),
      loadSource(() => api(`/api/v1/projects/${params.projectId}/targets`).then((p) => p.targets as Target[]), (v) => v.length === 0),
      loadSource(() => api(`/api/v1/projects/${params.projectId}/scientific/analysis-requests`).then((p) => p.requests as Record<string, unknown>[]), (v) => v.length === 0),
      loadSource(() => api(`/api/v1/projects/${params.projectId}/scientific/executions`).then((p) => p.executions as Execution[]), (v) => v.length === 0),
    ]);
    setProject(projectState); setDatasets(datasetsState); setLab(labState); setTargets(targetState); setRequests(requestState); setExecutions(executionState);
    if (datasetsState.data) {
      const statusResults = await Promise.allSettled(datasetsState.data.map((dataset) => api(`/api/v1/projects/${params.projectId}/datasets/${dataset.id}/status`)));
      const rows = statusResults.flatMap((item) => item.status === "fulfilled" ? [item.value as DatasetStatus] : []);
      setDatasetStatuses({ status: rows.length ? "loaded" : "unavailable", data: rows, error: rows.length < datasetsState.data.length ? "برخی وضعیت‌های Dataset در دسترس نبودند." : undefined });
    }
  }
  useEffect(() => { void refresh(); }, [params.projectId]);

  const count = (state: SourceState<unknown[]>) => state.status === "unavailable" ? "UNAVAILABLE" : state.data?.length ?? 0;
  const attention: { text: string; href: string }[] = [];
  for (const row of datasetStatuses.data ?? []) {
    const validationStatus = String(row.validation?.status ?? "");
    const mappingStatus = String(row.mapping?.status ?? "");
    const materializationStatus = String(row.materialization?.status ?? "");
    if (["failed", "incomplete"].includes(validationStatus)) attention.push({ text: "Dataset نیازمند بررسی Validation است.", href: `/projects/${params.projectId}/data` });
    if (mappingStatus && mappingStatus !== "approved" && mappingStatus !== "completed") attention.push({ text: "Dataset نیازمند بررسی Mapping است.", href: `/projects/${params.projectId}/data` });
    if (materializationStatus && materializationStatus !== "completed") attention.push({ text: "Materialization Dataset کامل نشده است.", href: `/projects/${params.projectId}/data` });
  }
  for (const execution of executions.data ?? []) if (["blocked", "failed", "partial"].includes(String(execution.status))) attention.push({ text: `Execution با وضعیت ${String(execution.status)} نیازمند توجه است.`, href: `/projects/${params.projectId}/scientific-analysis` });
  if (lab.data?.counts && Number(lab.data.counts.qualified_or_censored_results ?? 0) > 0) attention.push({ text: "نتایج Qualified/Censored در داده آزمایشگاهی وجود دارد و باید در تفسیر حفظ شود.", href: `/projects/${params.projectId}/laboratory` });

  return <main dir="rtl" style={styles.page}><header style={styles.header}><div><Link href="/projects" style={styles.back}>بازگشت به پروژه‌ها</Link><p style={styles.kicker}>GEONERVA / PROJECT DASHBOARD</p><h1 style={styles.title}>{project.data?.name ?? (project.status === "unavailable" ? "Dashboard پروژه" : "در حال بارگذاری...")}</h1><p style={styles.subtitle}>{project.data?.description ?? "این صفحه فقط وضعیت و رکوردهای قابل مشاهده پروژه را از APIهای project-scoped نمایش می‌دهد."}</p></div><button type="button" onClick={() => void refresh()} style={styles.button}>به‌روزرسانی</button></header>
    {error && <div style={styles.error}>{error}</div>}
    {project.data && <section style={styles.overview}><div><b>شناسه پروژه</b><code>{project.data.id}</code></div><div><b>مرحله</b><span>{stageLabels[project.data.stage] ?? project.data.stage}</span></div><div><b>محدوده قضایی</b><span>{project.data.jurisdiction_id ?? "NOT_AVAILABLE"}</span></div><div><b>آخرین به‌روزرسانی</b><span>{project.data.updated_at ?? "NOT_AVAILABLE"}</span></div></section>}
    <section style={styles.grid}><Metric title="Datasetهای ثبت‌شده" value={count(datasets)} source="GET /datasets" href={`/projects/${params.projectId}/data`} /><Metric title="Canonical Sample" value={lab.data ? lab.data.counts.samples ?? 0 : lab.status === "empty" ? 0 : "UNAVAILABLE"} source="Laboratory overview" href={`/projects/${params.projectId}/laboratory`} /><Metric title="Canonical Assay Result" value={lab.data ? lab.data.counts.assay_results ?? 0 : "UNAVAILABLE"} source="Laboratory overview" href={`/projects/${params.projectId}/laboratory`} /><Metric title="Observation Set" value={lab.data ? lab.data.counts.observation_sets ?? 0 : "UNAVAILABLE"} source="Laboratory overview" href={`/projects/${params.projectId}/laboratory`} /><Metric title="Targetهای موجود" value={count(targets)} source="GET /targets" href={`/projects/${params.projectId}/targets`} /><Metric title="Analysis Request" value={count(requests)} source="Scientific Analysis API" href={`/projects/${params.projectId}/scientific-analysis`} /><Metric title="Execution" value={count(executions)} source="Scientific Analysis API" href={`/projects/${params.projectId}/scientific-analysis`} /></section>
    <section style={styles.columns}><Panel title="Dataset و Ingestion" href={`/projects/${params.projectId}/data`}><SourceStateView state={datasetStatuses} empty="برای Datasetها وضعیت پردازش ثبت نشده است."><ul>{(datasetStatuses.data ?? []).map((row, i) => <li key={i}>{row.dataset?.file_name ?? row.dataset?.name ?? "Dataset"} — Validation: {String(row.validation?.status ?? "NOT_ASSESSED")} — Mapping: {String(row.mapping?.status ?? "NOT_ASSESSED")} — Materialization: {String(row.materialization?.status ?? "NOT_ASSESSED")}</li>)}</ul></SourceStateView></Panel>
      <Panel title="Laboratory و QA/QC" href={`/projects/${params.projectId}/laboratory`}><SourceStateView state={lab} empty="هیچ رکورد Laboratory ثبت نشده است.">{lab.data && <><p>Qualified/Censored: {lab.data.counts.qualified_or_censored_results ?? "NOT_ASSESSED"}</p><p>وضعیت QA/QC، Comparability و Readiness فقط از Workspace آزمایشگاه قابل مشاهده است؛ Dashboard امتیاز مستقل محاسبه نمی‌کند.</p><pre>{JSON.stringify(lab.data.scientific_integrity ?? {}, null, 2)}</pre></>}</SourceStateView></Panel>
      <Panel title="Targets و تحلیل علمی" href={`/projects/${params.projectId}/scientific-analysis`}><SourceStateView state={executions} empty="Execution یا Request علمی ثبت نشده است."><ul>{(executions.data ?? []).map((row, i) => <li key={i}>{String(row.algorithm_id ?? "algorithm unavailable")}@{String(row.algorithm_version ?? "version unavailable")} — {String(row.status ?? "NOT_ASSESSED")} — Scientific: {String(row.scientific_status ?? "NOT_ASSESSED")} — Review: {String(row.review_status ?? "UNREVIEWED")}</li>)}</ul></SourceStateView><p>Target count: {count(targets)}؛ جزئیات Lifecycle و Evidence در Workspace اهداف قابل مشاهده است.</p></Panel></section>
    <section style={styles.panel}><h2>موارد نیازمند توجه</h2>{attention.length === 0 ? <p style={styles.muted}>مورد actionable از داده‌های موجود شناسایی نشد؛ این به معنی تأیید علمی یا موفقیت کامل نیست.</p> : <ul>{attention.map((item, i) => <li key={i}><Link href={item.href}>{item.text}</Link></li>)}</ul>}</section>
  </main>;
}

function Metric({ title, value, source, href }: { title: string; value: string | number; source: string; href: string }) { return <Link href={href} style={styles.metric}><span>{title}</span><strong>{value}</strong><small>{source}</small></Link>; }
function Panel({ title, href, children }: { title: string; href: string; children: React.ReactNode }) { return <section style={styles.panel}><div style={styles.panelHead}><h2>{title}</h2><Link href={href}>ورود به Workspace</Link></div>{children}</section>; }
function SourceStateView<T>({ state, empty, children }: { state: SourceState<T>; empty: string; children: React.ReactNode }) { if (state.status === "unavailable") return <p style={styles.muted}>UNAVAILABLE — API یا Persistence در دسترس نیست. {state.error ?? ""}</p>; if (state.status === "empty") return <p style={styles.muted}>{empty}</p>; return <>{children}</>; }

const styles: Record<string, React.CSSProperties> = { page: { minHeight: "100vh", background: "#f4f6f5", color: "#182422", padding: "32px clamp(18px, 5vw, 76px)", fontFamily: "system-ui, sans-serif" }, header: { maxWidth: 1240, margin: "0 auto 26px", display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 18, borderBottom: "1px solid #d9e2de", paddingBottom: 24 }, back: { color: "#21685b", textDecoration: "none", fontSize: 13 }, kicker: { color: "#8b6b32", fontSize: 11, letterSpacing: ".16em", margin: "16px 0 7px", direction: "ltr" }, title: { fontSize: "clamp(28px, 4vw, 45px)", margin: 0, letterSpacing: "-.04em" }, subtitle: { color: "#62716c", maxWidth: 720, lineHeight: 1.7 }, button: { border: "1px solid #c7d9d1", borderRadius: 9, padding: "10px 14px", background: "white", color: "#21685b", cursor: "pointer" }, overview: { maxWidth: 1240, margin: "0 auto 18px", display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(180px,1fr))", gap: 10 }, overviewItem: {}, grid: { maxWidth: 1240, margin: "0 auto 22px", display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(170px,1fr))", gap: 12 }, metric: { background: "white", border: "1px solid #dce7e2", borderRadius: 14, padding: 16, textDecoration: "none", color: "#182422", display: "grid", gap: 7 }, metricStrong: {}, columns: { maxWidth: 1240, margin: "0 auto 22px", display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(min(100%,360px),1fr))", gap: 16 }, panel: { maxWidth: 1240, margin: "0 auto 18px", background: "white", border: "1px solid #dce7e2", borderRadius: 16, padding: 20, lineHeight: 1.8 }, panelHead: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }, error: { maxWidth: 1240, margin: "0 auto 16px", padding: 12, borderRadius: 10, background: "#fff0ed", color: "#9b3b2f" }, muted: { color: "#687873" } };
