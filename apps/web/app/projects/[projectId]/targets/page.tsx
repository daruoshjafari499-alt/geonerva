"use client";

import { FormEvent, useEffect, useState } from "react";
import { createClient } from "@/lib/supabase";

type Target = {
  target_id: string;
  name?: string;
  target_level?: string;
  target_type?: string | null;
  lifecycle_state?: string | null;
  version?: number | null;
  spatial_object_id?: string | null;
};
type Version = Record<string, any> & { id: string; version: number; supersedes_version_id?: string | null };
type LifecycleEvent = Record<string, any> & { id: string; seq: number; from_state?: string | null; to_state: string; reason: string; created_at?: string };
type EvidenceLink = Record<string, any> & { id: string; evidence_id: string; version: number; stance: string; evidence_domain: string; stance_reason: string; supersedes_link_id?: string | null };
type Intelligence = { target: Target; fusion: { note: string; unassessed_evidence_ids: string[]; domains_with_no_links: string[] }; maturity: { provisional: boolean; rule_set_version: string; dimensions: Record<string, { state: string; missing_information: string[] }> } };

const API = process.env.NEXT_PUBLIC_API_URL ?? "";
const labels: Record<string, string> = { candidate: "نامزد", under_review: "در حال بررسی", prioritized: "اولویت‌بندی‌شده", deferred: "به تعویق افتاده", rejected: "ردشده", withdrawn: "پس‌گرفته‌شده" };
const domains = ["geological_mapping", "lithology_stratigraphy", "structural_geology", "geochemistry", "geophysics", "drilling", "field_observation", "remote_sensing", "known_occurrence", "external_analysis", "other"];

export default function TargetsPage({ params }: { params: { projectId: string } }) {
  const [targets, setTargets] = useState<Target[]>([]);
  const [selectedTarget, setSelectedTarget] = useState<Target | null>(null);
  const [selected, setSelected] = useState<Intelligence | null>(null);
  const [versions, setVersions] = useState<Version[]>([]);
  const [events, setEvents] = useState<LifecycleEvent[]>([]);
  const [links, setLinks] = useState<EvidenceLink[]>([]);
  const [name, setName] = useState("");
  const [targetLevel, setTargetLevel] = useState("target");
  const [versionName, setVersionName] = useState("");
  const [versionReason, setVersionReason] = useState("");
  const [lifecycleState, setLifecycleState] = useState("under_review");
  const [lifecycleReason, setLifecycleReason] = useState("");
  const [evidenceId, setEvidenceId] = useState("");
  const [evidenceDomain, setEvidenceDomain] = useState(domains[0]);
  const [stance, setStance] = useState("supports");
  const [stanceReason, setStanceReason] = useState("");
  const [status, setStatus] = useState("");
  const [loading, setLoading] = useState(false);

  async function token() { const { data } = await createClient().auth.getSession(); return data.session?.access_token ?? null; }
  async function request(path: string, init?: RequestInit) {
    const accessToken = await token();
    if (!accessToken) throw new Error("ابتدا وارد حساب کاربری شوید.");
    const response = await fetch(`${API}${path}`, { ...init, headers: { Authorization: `Bearer ${accessToken}`, "Content-Type": "application/json", ...(init?.headers ?? {}) } });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.detail ?? "عملیات ناموفق بود.");
    return body;
  }

  async function loadTargets() {
    try { const body = await request(`/api/v1/projects/${params.projectId}/targets`); setTargets(body.targets ?? []); } catch (error) { setStatus((error as Error).message); }
  }
  async function loadTargetDetails(targetId: string) {
    try {
      const [intelligence, versionBody, eventBody, linkBody] = await Promise.all([
        request(`/api/v1/projects/${params.projectId}/targets/${targetId}/intelligence`),
        request(`/api/v1/projects/${params.projectId}/targets/${targetId}/versions`),
        request(`/api/v1/projects/${params.projectId}/targets/${targetId}/lifecycle`),
        request(`/api/v1/projects/${params.projectId}/targets/${targetId}/evidence-links`),
      ]);
      setSelected(intelligence); setVersions(versionBody.versions ?? []); setEvents(eventBody.events ?? []); setLinks(linkBody.links ?? []); setStatus("");
    } catch (error) { setStatus((error as Error).message); }
  }
  async function inspect(target: Target) { setSelectedTarget(target); await loadTargetDetails(target.target_id); }
  useEffect(() => { void loadTargets(); }, [params.projectId]);

  async function createTarget(event: FormEvent) { event.preventDefault(); if (!name.trim()) return; setLoading(true); try { await request(`/api/v1/projects/${params.projectId}/targets`, { method: "POST", body: JSON.stringify({ target_level: targetLevel, origin_type: "human_defined", name }) }); setName(""); setStatus("هدف با موفقیت ثبت شد."); await loadTargets(); } catch (error) { setStatus((error as Error).message); } finally { setLoading(false); } }
  async function createVersion(event: FormEvent) { event.preventDefault(); if (!selectedTarget || !versionName.trim() || !versionReason.trim()) return; setLoading(true); try { await request(`/api/v1/projects/${params.projectId}/targets/${selectedTarget.target_id}/versions`, { method: "POST", body: JSON.stringify({ name: versionName, reason: versionReason }) }); setVersionName(""); setVersionReason(""); setStatus("نسخه جدید ثبت شد."); await loadTargetDetails(selectedTarget.target_id); await loadTargets(); } catch (error) { setStatus((error as Error).message); } finally { setLoading(false); } }
  async function createLifecycle(event: FormEvent) { event.preventDefault(); if (!selectedTarget || !lifecycleReason.trim()) return; setLoading(true); try { await request(`/api/v1/projects/${params.projectId}/targets/${selectedTarget.target_id}/lifecycle`, { method: "POST", body: JSON.stringify({ to_state: lifecycleState, reason: lifecycleReason }) }); setLifecycleReason(""); setStatus("رویداد چرخه عمر ثبت شد."); await loadTargetDetails(selectedTarget.target_id); await loadTargets(); } catch (error) { setStatus((error as Error).message); } finally { setLoading(false); } }
  async function createEvidenceLink(event: FormEvent) { event.preventDefault(); if (!selectedTarget || !evidenceId.trim() || !stanceReason.trim()) return; setLoading(true); try { await request(`/api/v1/projects/${params.projectId}/targets/${selectedTarget.target_id}/evidence-links`, { method: "POST", body: JSON.stringify({ evidence_id: evidenceId, evidence_domain: evidenceDomain, stance, stance_reason: stanceReason }) }); setEvidenceId(""); setStanceReason(""); setStatus("ارتباط شواهد ثبت شد؛ برای Supersede، همان Evidence ID را با Stance جدید ارسال کنید."); await loadTargetDetails(selectedTarget.target_id); } catch (error) { setStatus((error as Error).message); } finally { setLoading(false); } }

  return <main dir="rtl" style={{ maxWidth: 1150, margin: "0 auto", padding: "2rem", fontFamily: "sans-serif" }}>
    <h1>هوش هدف اکتشافی</h1><p>همه عملیات این صفحه از API واقعی استفاده می‌کنند. خروجی، امتیاز اقتصادی یا اعلام ذخیره نیست.</p>
    <form onSubmit={createTarget} style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", margin: "1.5rem 0" }}><input aria-label="نام هدف" value={name} onChange={e => setName(e.target.value)} placeholder="نام هدف" /><select aria-label="سطح هدف" value={targetLevel} onChange={e => setTargetLevel(e.target.value)}><option value="target">هدف</option><option value="zone">زون</option></select><button disabled={loading || !name.trim()}>ثبت هدف</button></form>
    {status && <p role="status">{status}</p>}
    <section><h2>فهرست اهداف</h2>{targets.length === 0 ? <p>هنوز هدف قابل مشاهده‌ای ثبت نشده است.</p> : <ul>{targets.map(target => <li key={target.target_id} style={{ marginBottom: "0.5rem" }}><strong>{target.name ?? "بدون نام"}</strong> — {target.target_level ?? "—"} — {labels[target.lifecycle_state ?? ""] ?? target.lifecycle_state ?? "بدون وضعیت"} — نسخه {target.version ?? "—"} <button onClick={() => void inspect(target)}>مدیریت و مشاهده تاریخچه</button></li>)}</ul>}</section>
    {selectedTarget && <section style={{ marginTop: "2rem", borderTop: "2px solid #333", paddingTop: "1rem" }}><h2>مدیریت: {selectedTarget.name ?? selectedTarget.target_id}</h2>
      <h3>نسخه‌ها</h3><form onSubmit={createVersion} style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}><input aria-label="نام نسخه" value={versionName} onChange={e => setVersionName(e.target.value)} placeholder="نام نسخه جدید" /><input aria-label="دلیل نسخه" value={versionReason} onChange={e => setVersionReason(e.target.value)} placeholder="دلیل اجباری تغییر" /><button disabled={loading || !versionName.trim() || !versionReason.trim()}>ثبت نسخه جدید</button></form><ul>{versions.map((version, index) => <li key={version.id}>V{version.version}: {version.name} — دلیل: {version.reason ?? "—"} — supersedes: {version.supersedes_version_id ?? "ریشه"}{index > 0 && <span> — تغییر نسبت به نسخه قبلی ثبت شده است</span>}</li>)}</ul>
      <h3>Timeline چرخه عمر</h3><form onSubmit={createLifecycle} style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}><select aria-label="وضعیت جدید" value={lifecycleState} onChange={e => setLifecycleState(e.target.value)}>{Object.keys(labels).map(state => <option key={state} value={state}>{labels[state]}</option>)}</select><input aria-label="دلیل رویداد" value={lifecycleReason} onChange={e => setLifecycleReason(e.target.value)} placeholder="دلیل اجباری رویداد" /><button disabled={loading || !lifecycleReason.trim()}>ثبت رویداد</button></form><ol>{events.map(event => <li key={event.id}>{event.created_at ?? "زمان نامشخص"}: {labels[event.from_state ?? ""] ?? "شروع"} ← {labels[event.to_state] ?? event.to_state} — {event.reason} — actor: {event.created_by ?? "نامشخص"}</li>)}</ol>
      <h3>ارتباط شواهد</h3><form onSubmit={createEvidenceLink} style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}><input aria-label="شناسه شاهد" value={evidenceId} onChange={e => setEvidenceId(e.target.value)} placeholder="Evidence ID" /><select aria-label="حوزه شاهد" value={evidenceDomain} onChange={e => setEvidenceDomain(e.target.value)}>{domains.map(domain => <option key={domain} value={domain}>{domain}</option>)}</select><select aria-label="موضع شاهد" value={stance} onChange={e => setStance(e.target.value)}><option value="supports">supports</option><option value="contradicts">contradicts</option><option value="neutral">neutral</option></select><input aria-label="دلیل ارتباط" value={stanceReason} onChange={e => setStanceReason(e.target.value)} placeholder="دلیل اجباری ارتباط" /><button disabled={loading || !evidenceId.trim() || !stanceReason.trim()}>افزودن / Supersede</button></form><ul>{links.map(link => <li key={link.id}>Evidence {link.evidence_id} — V{link.version} — {link.stance} — {link.evidence_domain} — {link.stance_reason} — supersedes: {link.supersedes_link_id ?? "ریشه"}</li>)}</ul>
      {selected && <><h3>Projection توضیح‌پذیر</h3><p>{selected.fusion.note}</p><p>نسخه قواعد: {selected.maturity.rule_set_version} — موقت: {selected.maturity.provisional ? "بله" : "خیر"}</p><p>Evidenceهای بدون اتصال: {selected.fusion.unassessed_evidence_ids.length} — حوزه‌های بدون اتصال: {selected.fusion.domains_with_no_links.join("، ") || "موردی نیست"}</p></>}
    </section>}
  </main>;
}
