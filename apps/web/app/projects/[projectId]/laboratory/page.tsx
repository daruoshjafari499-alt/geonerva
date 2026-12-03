"use client";

import { FormEvent, useEffect, useState } from "react";
import { createClient } from "@/lib/supabase";

type ObservationSet = { id: string; status: string; dataset_id: string; version?: number };
type Overview = { counts: Record<string, number>; datasets: { id: string; file_name: string | null; dataset_type: string | null }[]; observation_sets: ObservationSet[] };
const API = process.env.NEXT_PUBLIC_API_URL;

export default function LaboratoryWorkspace({ params }: { params: { projectId: string } }) {
  const supabase = createClient();
  const [overview, setOverview] = useState<Overview | null>(null);
  const [status, setStatus] = useState("");
  const [selectedSet, setSelectedSet] = useState("");
  const [datasetId, setDatasetId] = useState("");
  const [runId, setRunId] = useState("");
  const [setKind, setSetKind] = useState("laboratory_assay");
  const [qaqcType, setQaqcType] = useState("reference_material");
  const [qaqcId, setQaqcId] = useState("");
  const [analyte, setAnalyte] = useState("au");
  const [observed, setObserved] = useState("");
  const [reference, setReference] = useState("");
  const [referenceSource, setReferenceSource] = useState("");
  const [ruleSetId, setRuleSetId] = useState("");
  const [ruleSetVersion, setRuleSetVersion] = useState("1.0.0");
  const [crmTolerance, setCrmTolerance] = useState("");
  const [qaqcHistory, setQaqcHistory] = useState<Record<string, unknown>[]>([]);
  const [setHistory, setSetHistory] = useState<Record<string, unknown>[]>([]);
  const [readiness, setReadiness] = useState<Record<string, unknown> | null>(null);
  const [comparability, setComparability] = useState<Record<string, unknown> | null>(null);
  const [performanceResult, setPerformanceResult] = useState<Record<string, unknown> | null>(null);
  const [recommendationStatus, setRecommendationStatus] = useState("");

  async function accessToken() {
    const { data } = await supabase.auth.getSession();
    return data.session?.access_token;
  }
  async function api(path: string, init?: RequestInit) {
    const token = await accessToken();
    if (!token) throw new Error("ابتدا وارد حساب کاربری شوید.");
    const response = await fetch(`${API}${path}`, { ...init, headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", ...(init?.headers ?? {}) } });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail ?? response.statusText);
    return payload;
  }
  async function refresh() {
    try { setOverview(await api(`/api/v1/projects/${params.projectId}/laboratory/overview`)); }
    catch (error) { setStatus(String(error)); }
  }
  useEffect(() => { refresh(); }, [params.projectId]);

  async function createSet(event: FormEvent) {
    event.preventDefault();
    try {
      await api(`/api/v1/projects/${params.projectId}/laboratory/observation-sets`, { method: "POST", body: JSON.stringify({ dataset_id: datasetId, canonical_materialization_run_id: runId, set_kind: { id: setKind, label: setKind, vocabulary_version: "1.0.0" }, synthetic: false }) });
      setStatus("Observation Set ایجاد شد."); await refresh();
    } catch (error) { setStatus(String(error)); }
  }
  async function selectSet(id: string) {
    setSelectedSet(id);
    try {
      const [qaqc, history, recs] = await Promise.all([
        api(`/api/v1/projects/${params.projectId}/laboratory/observation-sets/${id}/qaqc/evaluations`),
        api(`/api/v1/projects/${params.projectId}/laboratory/observation-sets/${id}/history`),
        api(`/api/v1/projects/${params.projectId}/laboratory/recommendations?observation_set_id=${encodeURIComponent(id)}`),
      ]);
      setQaqcHistory(qaqc.evaluations ?? []); setSetHistory(history.history ?? []);
      setRecommendationStatus(recs.available ? "پیشنهاد معتبر موجود است." : "پیشنهاد معتبر تولید نشده است؛ سیستم پیشنهاد حدسی تولید نمی‌کند.");
    } catch (error) { setStatus(String(error)); }
  }
  async function submitQaqc(event: FormEvent) {
    event.preventDefault();
    if (!selectedSet) { setStatus("ابتدا Observation Set را انتخاب کنید."); return; }
    try {
      const payload = { control: { qaqc_control_id: qaqcId, project_id: params.projectId, observation_set_id: selectedSet, control_type: qaqcType, analyte: { id: analyte, label: analyte, vocabulary_version: "1.0.0" }, observed_value_numeric: observed || null, observed_unit: { id: "ppm", label: "ppm", vocabulary_version: "1.0.0" }, reference_value_numeric: reference || null, reference_unit: { id: "ppm", label: "ppm", vocabulary_version: "1.0.0" }, reference_source: referenceSource || null }, rule_set: { rule_set_id: ruleSetId, version: ruleSetVersion, purpose: "batch_review", source: "user-supplied versioned policy", rationale: "Must be reviewed by the project scientist", crm_tolerance_absolute: crmTolerance || null }, detection_limit: null };
      await api(`/api/v1/projects/${params.projectId}/laboratory/observation-sets/${selectedSet}/qaqc/evaluate`, { method: "POST", body: JSON.stringify(payload) });
      setStatus("ارزیابی QA/QC اجرا و ثبت شد؛ داده Canonical تغییر نکرد."); await selectSet(selectedSet);
    } catch (error) { setStatus(String(error)); }
  }
  async function submitReadiness() {
    if (!selectedSet) return;
    try { const result = await api(`/api/v1/projects/${params.projectId}/laboratory/observation-sets/${selectedSet}/readiness/evaluate`, { method: "POST", body: JSON.stringify({ input_data: { algorithm_id: "descriptive.v1", has_canonical_assays: true, mapping_materialization_valid: true, has_method_context: false, method_performance_status: "not_assessed", unit_consistency: "not_assessed", sample_information_status: "not_assessed", spatial_information_required: false, spatial_information_available: false, method_comparability: "not_assessed", allow_qaqc_warnings: true, allow_qaqc_failures: false } }) }); setReadiness(result.readiness); setStatus("Readiness از موتور علمی دریافت شد."); }
    catch (error) { setStatus(String(error)); }
  }
  async function submitPerformance(event: FormEvent) {
    event.preventDefault();
    try { const result = await api(`/api/v1/projects/${params.projectId}/laboratory/method-performance`, { method: "POST", body: JSON.stringify({ analyte: { id: analyte, label: analyte, vocabulary_version: "1.0.0" }, method_context_id: "method-context-reference", unit: { id: "ppm", label: "ppm", vocabulary_version: "1.0.0" }, detection_limit: { value: observed || null, unit: "ppm", basis: "user supplied" }, quantification_limit: { value: reference || null, unit: "ppm", basis: "user supplied" }, performance_limitations: ["Requires scientific review"], provenance: { source: "local synthetic workflow" }, synthetic: true }) }); setPerformanceResult(result.performance); setStatus("Analyte Method Performance ثبت شد."); }
    catch (error) { setStatus(String(error)); }
  }
  async function submitComparability() {
    try { const result = await api(`/api/v1/projects/${params.projectId}/laboratory/comparability/assessments`, { method: "POST", body: JSON.stringify({ analyte: { id: analyte, label: analyte, vocabulary_version: "1.0.0" }, left_context: { method_context_id: "left", version: 1, analytical_method: { id: "method-left", label: "Method left", vocabulary_version: "1.0.0" } }, right_context: { method_context_id: "right", version: 1, analytical_method: { id: "method-right", label: "Method right", vocabulary_version: "1.0.0" } }, left_unit: { id: "ppm", label: "ppm", vocabulary_version: "1.0.0" }, right_unit: { id: "ppm", label: "ppm", vocabulary_version: "1.0.0" }, rule_set: { rule_set_id: "comparability-review", version: "1.0.0", source: "user supplied", rationale: "No implicit equivalence", required_factors: [] }, observation_set_ids: selectedSet ? [selectedSet] : [] }) }); setComparability(result.assessment); setStatus("Comparability از موتور علمی دریافت شد."); }
    catch (error) { setStatus(String(error)); }
  }

  return <main dir="rtl" style={{ maxWidth: 1150, margin: "0 auto", padding: "2rem", fontFamily: "sans-serif" }}>
    <h1>فضای کاری هوش آزمایشگاهی</h1>
    <p>تمام وضعیت‌ها و محدودیت‌ها از API و موتورهای علمی موجود خوانده می‌شوند؛ Frontend امتیاز یا نتیجه علمی جدید محاسبه نمی‌کند.</p>
    {overview && <section style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(150px,1fr))", gap: "0.75rem" }}>{Object.entries(overview.counts).map(([key, value]) => <div key={key} style={{ border: "1px solid #ddd", padding: "1rem" }}><strong>{value}</strong><br />{key}</div>)}</section>}
    <section style={{ marginTop: "1.5rem" }}><h2>Observation Set جدید</h2><form onSubmit={createSet} style={{ display: "grid", gap: "0.5rem", maxWidth: 560 }}><input required placeholder="Dataset ID" value={datasetId} onChange={(e) => setDatasetId(e.target.value)} /><input required placeholder="Canonical Materialization Run ID" value={runId} onChange={(e) => setRunId(e.target.value)} /><input required placeholder="نوع مجموعه" value={setKind} onChange={(e) => setSetKind(e.target.value)} /><button type="submit">ایجاد مجموعه</button></form></section>
    <section style={{ marginTop: "1.5rem" }}><h2>مجموعه‌های موجود</h2><ul>{overview?.observation_sets.map((item) => <li key={item.id}>{item.id} — {item.status} — Dataset: {item.dataset_id} <button type="button" onClick={() => selectSet(item.id)}>انتخاب</button></li>)}</ul></section>
    {selectedSet && <>
      <section style={{ marginTop: "1.5rem", border: "1px solid #ddd", padding: "1rem" }}><h2>QA/QC Control و Evaluation</h2><p>Rule Set باید نسخه‌دار و توسط کاربر علمی تأییدشده باشد؛ سیستم Threshold عمومی اختراع نمی‌کند.</p><form onSubmit={submitQaqc} style={{ display: "grid", gap: "0.5rem", maxWidth: 650 }}><select value={qaqcType} onChange={(e) => setQaqcType(e.target.value)}><option value="reference_material">CRM / Standard</option><option value="blank">Blank</option><option value="duplicate">Duplicate</option><option value="replicate">Replicate</option><option value="batch_control">Batch Control</option></select><input required placeholder="Control ID" value={qaqcId} onChange={(e) => setQaqcId(e.target.value)} /><input required placeholder="Analyte ID" value={analyte} onChange={(e) => setAnalyte(e.target.value)} /><input placeholder="Observed numeric value" value={observed} onChange={(e) => setObserved(e.target.value)} /><input placeholder="Reference numeric value" value={reference} onChange={(e) => setReference(e.target.value)} /><input placeholder="Reference source" value={referenceSource} onChange={(e) => setReferenceSource(e.target.value)} /><input required placeholder="Rule Set ID" value={ruleSetId} onChange={(e) => setRuleSetId(e.target.value)} /><input required placeholder="Rule Set version" value={ruleSetVersion} onChange={(e) => setRuleSetVersion(e.target.value)} /><input placeholder="CRM tolerance from approved policy" value={crmTolerance} onChange={(e) => setCrmTolerance(e.target.value)} /><button type="submit">اجرای ارزیابی QA/QC</button></form><h3>Evaluation History</h3><ul>{qaqcHistory.map((item, index) => <li key={index}>{JSON.stringify(item)}</li>)}</ul></section>
      <section style={{ marginTop: "1.5rem", border: "1px solid #ddd", padding: "1rem" }}><h2>Method Comparability</h2><button type="button" onClick={submitComparability}>اجرای ارزیابی Comparability</button>{comparability && <pre style={{ whiteSpace: "pre-wrap" }}>{JSON.stringify(comparability, null, 2)}</pre>}</section>
      <section style={{ marginTop: "1.5rem", border: "1px solid #ddd", padding: "1rem" }}><h2>Scientific Readiness</h2><button type="button" onClick={submitReadiness}>بررسی Readiness</button>{readiness && <pre style={{ whiteSpace: "pre-wrap" }}>{JSON.stringify(readiness, null, 2)}</pre>}</section>
      <section style={{ marginTop: "1.5rem", border: "1px solid #ddd", padding: "1rem" }}><h2>Analyte Method Performance</h2><form onSubmit={submitPerformance} style={{ display: "grid", gap: "0.5rem", maxWidth: 650 }}><input placeholder="DL" value={observed} onChange={(e) => setObserved(e.target.value)} /><input placeholder="QL" value={reference} onChange={(e) => setReference(e.target.value)} /><input placeholder="Method Context ID" defaultValue="method-context-reference" /><button type="submit">ثبت Performance</button></form>{performanceResult && <pre style={{ whiteSpace: "pre-wrap" }}>{JSON.stringify(performanceResult, null, 2)}</pre>}</section>
      <section style={{ marginTop: "1.5rem", border: "1px solid #ddd", padding: "1rem" }}><h2>Version History</h2><ul>{setHistory.map((item, index) => <li key={index}>{JSON.stringify(item)}</li>)}</ul><p>{recommendationStatus}</p></section>
    </>}
    {status && <p>{status}</p>}
  </main>;
}
