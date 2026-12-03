"use client";

import { FormEvent, useEffect, useState } from "react";
import { createClient } from "@/lib/supabase";

type ObservationSet = { id: string; status: string; dataset_id: string; version?: number };
type Algorithm = { algorithm_id: string; version: string; input_schema_version: string; output_schema_version: string; definition: { name: string; purpose: string; input_schema_id: string; output_schema_id: string; known_limitations: string[] } };
type Execution = { execution_id: string; status: string; algorithm_id: string; algorithm_version: string; readiness_status?: string; warnings?: string[]; limitations?: string[]; created_at?: string };

const API = process.env.NEXT_PUBLIC_API_URL;

export default function ScientificAnalysisWorkspace({ params }: { params: { projectId: string } }) {
  const supabase = createClient();
  const [sets, setSets] = useState<ObservationSet[]>([]);
  const [algorithms, setAlgorithms] = useState<Algorithm[]>([]);
  const [executions, setExecutions] = useState<Execution[]>([]);
  const [selectedSet, setSelectedSet] = useState("");
  const [selectedAlgorithm, setSelectedAlgorithm] = useState("descriptive-statistics@0.1.0");
  const [purpose, setPurpose] = useState("Descriptive review of a selected Observation Set");
  const [recordsJson, setRecordsJson] = useState("");
  const [readinessJson, setReadinessJson] = useState("");
  const [status, setStatus] = useState("");
  const [selectedExecution, setSelectedExecution] = useState<Execution | null>(null);
  const [trace, setTrace] = useState<unknown[]>([]);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [reviewDecision, setReviewDecision] = useState("ACCEPT");

  async function token() { return (await supabase.auth.getSession()).data.session?.access_token; }
  async function api(path: string, init?: RequestInit) {
    const accessToken = await token();
    if (!accessToken) throw new Error("ابتدا وارد حساب کاربری شوید.");
    const response = await fetch(`${API}${path}`, { ...init, headers: { Authorization: `Bearer ${accessToken}`, "Content-Type": "application/json", ...(init?.headers ?? {}) } });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail ?? response.statusText);
    return payload;
  }
  async function refresh() {
    try {
      const [setPayload, algorithmPayload, executionPayload] = await Promise.all([
        api(`/api/v1/projects/${params.projectId}/laboratory/observation-sets`),
        api(`/api/v1/projects/${params.projectId}/scientific/algorithms`),
        api(`/api/v1/projects/${params.projectId}/scientific/executions`),
      ]);
      setSets(setPayload.observation_sets ?? []); setAlgorithms(algorithmPayload.algorithms ?? []); setExecutions(executionPayload.executions ?? []);
      if (!selectedSet && setPayload.observation_sets?.[0]) setSelectedSet(setPayload.observation_sets[0].id);
    } catch (error) { setStatus(String(error)); }
  }
  useEffect(() => { refresh(); }, [params.projectId]);

  function selectedDefinition() { return algorithms.find((item) => `${item.algorithm_id}@${item.version}` === selectedAlgorithm); }
  function jsonValue(text: string, label: string) { try { return JSON.parse(text); } catch { throw new Error(`${label} باید JSON معتبر باشد.`); } }

  async function createAndExecute(event: FormEvent) {
    event.preventDefault();
    try {
      if (!selectedSet) throw new Error("Observation Set انتخاب نشده است.");
      if (!recordsJson.trim() || !readinessJson.trim()) throw new Error("برای جلوگیری از نتیجه ساختگی، Records و Readiness معتبر را از API/داده واقعی وارد کنید.");
      const definition = selectedDefinition();
      if (!definition) throw new Error("نسخه الگوریتم از Registry پیدا نشد.");
      const [algorithmId, algorithmVersion] = selectedAlgorithm.split("@");
      const set = sets.find((item) => item.id === selectedSet);
      const requestId = crypto.randomUUID();
      const manifest = { manifest_version: "1.0.0", observation_set_id: selectedSet, observation_set_version: set?.version ?? 1, canonical_assays: [], laboratory_observations: [], method_context_ids: [], qaqc_evaluation_ids: [], comparability_rule_set_version: "not-assessed", input_schema_version: definition.input_schema_version, hash_schema_version: "1.0.0", qaqc_rule_set_versions: [], readiness_policy_version: "1.0.0", unit_rule_versions: [] };
      const request = { interface_name: "geonerva.scientific-analysis", interface_version: "1.0.0", request_id: requestId, project_id: params.projectId, purpose, observation_set_id: selectedSet, algorithm_id: algorithmId, algorithm_version: algorithmVersion, input_schema_id: definition.definition.input_schema_id, input_schema_version: definition.input_schema_version, input_manifest: manifest, parameters: {}, prerequisites: [], requested_by: "authenticated-user" };
      await api(`/api/v1/projects/${params.projectId}/scientific/analysis-requests`, { method: "POST", body: JSON.stringify(request) });
      const executionPayload = await api(`/api/v1/projects/${params.projectId}/scientific/executions`, { method: "POST", body: JSON.stringify({ analysis_request: request, records: jsonValue(recordsJson, "Records"), readiness_input: jsonValue(readinessJson, "Readiness") }) });
      setStatus(executionPayload.result ? "Execution انجام شد؛ Result از API دریافت شد." : "Execution اجرا نشد یا مسدود شد؛ Result ساختگی تولید نشده است.");
      setResult(executionPayload.result ?? null); setSelectedExecution(executionPayload.execution); await refresh();
    } catch (error) { setStatus(String(error)); }
  }
  async function inspect(execution: Execution) {
    try { const [tracePayload, resultPayload] = await Promise.all([api(`/api/v1/projects/${params.projectId}/scientific/executions/${execution.execution_id}/trace`), api(`/api/v1/projects/${params.projectId}/scientific/executions/${execution.execution_id}/result`).catch(() => ({ result: null }))]); setSelectedExecution(execution); setTrace(tracePayload.trace ?? []); setResult(resultPayload.result ?? null); } catch (error) { setStatus(String(error)); }
  }
  async function review() {
    if (!selectedExecution) return;
    try { await api(`/api/v1/projects/${params.projectId}/scientific/executions/${selectedExecution.execution_id}/reviews`, { method: "POST", body: JSON.stringify({ event: { review_event_id: crypto.randomUUID(), project_id: params.projectId, target_type: "algorithm_execution", target_id: selectedExecution.execution_id, target_version: 1, decision: reviewDecision, reason: "Human review recorded from Scientific Analysis Workspace", reviewer_reference: "authenticated-user", review_timestamp: new Date().toISOString(), evidence_references: [] } }) }); setStatus("Human Review به‌صورت append-only ثبت شد."); } catch (error) { setStatus(String(error)); }
  }

  return <main dir="rtl" style={{ maxWidth: 1180, margin: "0 auto", padding: "2rem", fontFamily: "sans-serif" }}>
    <h1>فضای کاری تحلیل علمی</h1><p>این صفحه فقط Registry، Readiness، Execution، Result، Trace و Review واقعی را نمایش می‌دهد. هیچ Threshold، آمار یا Recommendation در Frontend محاسبه نمی‌شود.</p>
    <section style={{ border: "1px solid #ddd", padding: "1rem", marginTop: "1rem" }}><h2>قرارداد و ورودی تحلیل</h2><form onSubmit={createAndExecute} style={{ display: "grid", gap: ".55rem" }}>
      <label>Observation Set<select value={selectedSet} onChange={(e) => setSelectedSet(e.target.value)}><option value="">انتخاب کنید</option>{sets.map((item) => <option key={item.id} value={item.id}>{item.id} — {item.status}</option>)}</select></label>
      <label>Algorithm Registry<select value={selectedAlgorithm} onChange={(e) => setSelectedAlgorithm(e.target.value)}>{algorithms.map((item) => <option key={`${item.algorithm_id}@${item.version}`} value={`${item.algorithm_id}@${item.version}`}>{item.definition.name} — {item.version}</option>)}</select></label>
      <input value={purpose} onChange={(e) => setPurpose(e.target.value)} placeholder="Purpose" required />
      <p style={{ color: "#64746e", fontSize: 12 }}>Hashهای Snapshot و Parameters توسط Backend از Records و Parameters واقعی محاسبه می‌شوند؛ Frontend مجاز به تعیین یا override آن‌ها نیست.</p>
      <textarea value={recordsJson} onChange={(e) => setRecordsJson(e.target.value)} placeholder='Canonical projection records as JSON array; e.g. [{"analyte":"Au","value_numeric":1.2,"value_raw":"1.2","result_status":"reported"}]' rows={5} required />
      <textarea value={readinessJson} onChange={(e) => setReadinessJson(e.target.value)} placeholder="ScientificReadinessInput JSON صادرشده از API آزمایشگاه؛ مقدار واقعی وارد کنید، نه نمونه حدسی." rows={7} required />
      <button type="submit">ثبت Request و Execute</button>
    </form></section>
    <section style={{ marginTop: "1rem" }}><h2>Algorithm Registry</h2>{algorithms.map((item) => <pre key={`${item.algorithm_id}@${item.version}`} style={{ whiteSpace: "pre-wrap" }}>{JSON.stringify(item, null, 2)}</pre>)}</section>
    <section style={{ marginTop: "1rem" }}><h2>Execution History</h2><ul>{executions.map((item) => <li key={item.execution_id}>{item.execution_id} — {item.status} — readiness: {item.readiness_status ?? "unknown"} <button type="button" onClick={() => inspect(item)}>مشاهده Result/Trace</button></li>)}</ul></section>
    {selectedExecution && <section style={{ marginTop: "1rem", border: "1px solid #ddd", padding: "1rem" }}><h2>Execution {selectedExecution.execution_id}</h2><p>Warnings: {(selectedExecution.warnings ?? []).join(" | ") || "ندارد"}</p><p>Limitations: {(selectedExecution.limitations ?? []).join(" | ") || "ندارد"}</p><h3>Trace</h3><pre style={{ whiteSpace: "pre-wrap" }}>{JSON.stringify(trace, null, 2)}</pre><h3>Result immutable</h3><pre style={{ whiteSpace: "pre-wrap" }}>{JSON.stringify(result, null, 2)}</pre><select value={reviewDecision} onChange={(e) => setReviewDecision(e.target.value)}><option>ACCEPT</option><option>REJECT</option><option>REQUEST_REVISION</option><option>NEEDS_MORE_DATA</option></select> <button type="button" onClick={review}>ثبت Human Review</button></section>}
    {status && <p style={{ marginTop: "1rem" }}>{status}</p>}
  </main>;
}
