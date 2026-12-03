"use client";

// Sprint 2 / Part 1 -- minimal ingestion UI.
// Deliberately simple: list what exists, upload a document or a dataset,
// show basic status. No preview, no charts, no interpretation -- those come
// later (see docs/ROADMAP.md, Sprint 2 / Part 2+).

import { useEffect, useState } from "react";
import { createClient } from "@/lib/supabase";

type DocumentRow = {
  id: string;
  file_name: string | null;
  document_type: string | null;
  file_size: number | null;
  created_at: string;
};

type DatasetRow = {
  id: string;
  file_name: string | null;
  dataset_type: string | null;
  file_size: number | null;
  created_at: string;
};

type DatasetStageStatus = {
  upload: string;
  validation: { status?: string } | null;
  mapping: { status?: string } | null;
  materialization: { status?: string; summary?: { sample_count?: number; assay_result_count?: number } } | null;
};

type ValidationSummary = {
  status: "passed" | "warning" | "failed";
  finding_count: number;
  summary: { counts: { error: number; warning: number; info: number } };
};

type MappingResult = {
  schema_mapping_result_id: string;
  source_field: string;
  sample_values: (string | number)[];
  canonical_field: string | null;
  effective_canonical_field: string | null;
  confidence: "high" | "medium" | "low";
  source_unit: string | null;
  reason: string;
  status: "pending" | "approved" | "rejected";
  review_count: number;
  latest_review: { decision: string; reason: string | null; created_at: string } | null;
};

type MappingRunSummary = {
  schema_mapping_run_id: string;
  field_count: number;
  suggested: number;
  needs_review: number;
};

// Canonical-field -> plain Persian meaning, for Mine Owner Mode (directive
// §17). Professional Mode is the raw canonical_field/mapping_method/reason,
// shown via the "جزئیات فنی" details toggle -- one data model, two views.
const CANONICAL_FIELD_LABELS_FA: Record<string, string> = {
  sample_id: "شماره نمونه",
  "drillhole.hole_id": "شناسه گمانه حفاری",
  "drillhole.from": "عمق شروع بازه",
  "drillhole.to": "عمق پایان بازه",
  "coordinate.latitude": "عرض جغرافیایی",
  "coordinate.longitude": "طول جغرافیایی",
  "coordinate.easting": "مختصات Easting",
  "coordinate.northing": "مختصات Northing",
  "assay.gold": "عیار طلا",
  "assay.silver": "عیار نقره",
  "assay.copper": "عیار مس",
};

const CONFIDENCE_LABELS_FA: Record<string, string> = { high: "زیاد", medium: "متوسط", low: "کم" };
const MAPPING_STATUS_LABELS_FA: Record<string, string> = {
  pending: "در انتظار بررسی", approved: "تأیید شده", rejected: "رد شده",
};
// Canonical fields a human can pick from when overriding an ambiguous/wrong
// suggestion (directive §16 -- Approve on an ambiguous field is only
// enabled once a valid canonical field has been explicitly chosen).
const CANONICAL_FIELD_OPTIONS = [
  "sample_id", "drillhole.hole_id", "drillhole.from", "drillhole.to",
  "coordinate.latitude", "coordinate.longitude", "coordinate.easting", "coordinate.northing",
  "assay.gold", "assay.silver", "assay.copper", "assay.lead", "assay.zinc",
  "assay.iron", "assay.arsenic", "assay.antimony", "assay.molybdenum", "assay.nickel", "assay.cobalt",
];

// Mine Owner Mode phrasing -- see docs/ARCHITECTURE.md "one brain, two
// languages". Professional Mode (rule_code/field/row/raw value) is available
// by expanding a result; not built as a separate app.
const STATUS_LABELS: Record<string, string> = {
  passed: "این فایل بدون مشکل قابل استفاده است.",
  warning: "این فایل قابل بررسی است، اما نکاتی نیاز به توجه دارد.",
  failed: "این فایل قبل از استفاده نیاز به اصلاح یا بررسی دارد.",
};

// Labels stay simple/Persian for the non-expert "Mine Owner Mode" (see
// docs/ARCHITECTURE.md, "one brain, two languages"). The underlying data
// model (documents/datasets tables) stays generic and extensible.
const DOCUMENT_LABELS: Record<string, string> = {
  report: "گزارش پروژه",
  field_note: "یادداشت میدانی",
  image: "تصویر",
  other: "سایر داده‌ها",
};

const DATASET_LABELS: Record<string, string> = {
  csv: "داده آزمایشگاهی (CSV)",
  xlsx: "داده آزمایشگاهی (Excel)",
  xls: "داده آزمایشگاهی (Excel)",
  other: "سایر داده‌ها",
};

export default function ProjectDataPage({ params }: { params: { projectId: string } }) {
  const [documents, setDocuments] = useState<DocumentRow[]>([]);
  const [datasets, setDatasets] = useState<DatasetRow[]>([]);
  const [status, setStatus] = useState<string>("");
  const [validationResults, setValidationResults] = useState<Record<string, ValidationSummary>>({});
  const [mappingRuns, setMappingRuns] = useState<Record<string, MappingRunSummary>>({});
  const [mappingResults, setMappingResults] = useState<Record<string, MappingResult[]>>({});
  const [datasetStatuses, setDatasetStatuses] = useState<Record<string, DatasetStageStatus>>({});
  const [overrideChoice, setOverrideChoice] = useState<Record<string, string>>({});
  const [showTechnical, setShowTechnical] = useState<Record<string, boolean>>({});
  const supabase = createClient();

  async function refresh() {
    const [docs, ds] = await Promise.all([
      supabase.from("documents").select("*").eq("project_id", params.projectId).order("created_at", { ascending: false }),
      supabase.from("datasets").select("*").eq("project_id", params.projectId).order("created_at", { ascending: false }),
    ]);
    setDocuments((docs.data as DocumentRow[]) ?? []);
    setDatasets((ds.data as DatasetRow[]) ?? []);
    if (docs.error || ds.error) {
      setStatus("دریافت فایل‌ها از سرویس داده ناموفق بود؛ اتصال یا دسترسی پروژه را بررسی کنید.");
      return;
    }
    const { data: sessionData } = await supabase.auth.getSession();
    if (!sessionData.session) return;
    const statuses = await Promise.all(
      ((ds.data as DatasetRow[]) ?? []).map(async (dataset) => {
        const response = await fetch(
          `${process.env.NEXT_PUBLIC_API_URL}/api/v1/projects/${params.projectId}/datasets/${dataset.id}/status`,
          { headers: { Authorization: `Bearer ${sessionData.session!.access_token}` } }
        );
        return response.ok ? ([dataset.id, (await response.json()).stages] as const) : null;
      })
    );
    setDatasetStatuses(Object.fromEntries(statuses.filter((item): item is readonly [string, DatasetStageStatus] => item !== null)));
  }

  useEffect(() => {
    refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params.projectId]);

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>, kind: "document" | "dataset") {
    const file = e.target.files?.[0];
    if (!file) return;
    setStatus(`در حال آپلود ${file.name} ...`);

    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (!session) {
      setStatus("ابتدا وارد حساب کاربری شوید.");
      return;
    }

    const endpoint =
      kind === "document"
        ? `/api/v1/projects/${params.projectId}/documents`
        : `/api/v1/projects/${params.projectId}/datasets`;
    const body = new FormData();
    body.append("file", file);

    try {
      const res = await fetch(process.env.NEXT_PUBLIC_API_URL + endpoint, {
        method: "POST",
        headers: { Authorization: `Bearer ${session.access_token}` },
        body,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        setStatus(`آپلود ناموفق: ${err.detail ?? res.statusText}`);
        return;
      }
      setStatus("آپلود با موفقیت انجام شد.");
      await refresh();
    } catch (err) {
      setStatus(`آپلود ناموفق: ${String(err)}`);
    }
  }

  async function handleValidate(datasetId: string) {
    setStatus("در حال بررسی داده ...");
    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (!session) {
      setStatus("ابتدا وارد حساب کاربری شوید.");
      return;
    }
    try {
      const res = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL}/api/v1/projects/${params.projectId}/datasets/${datasetId}/validate`,
        { method: "POST", headers: { Authorization: `Bearer ${session.access_token}` } }
      );
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        setStatus(`بررسی ناموفق: ${err.detail ?? res.statusText}`);
        return;
      }
      const result: ValidationSummary = await res.json();
      setValidationResults((prev) => ({ ...prev, [datasetId]: result }));
      setStatus("");
    } catch (err) {
      setStatus(`بررسی ناموفق: ${String(err)}`);
    }
  }

  async function handleMap(datasetId: string) {
    setStatus("در حال تطبیق ساختار داده ...");
    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (!session) {
      setStatus("ابتدا وارد حساب کاربری شوید.");
      return;
    }
    try {
      const res = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL}/api/v1/projects/${params.projectId}/datasets/${datasetId}/map`,
        { method: "POST", headers: { Authorization: `Bearer ${session.access_token}` } }
      );
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        setStatus(`تطبیق ناموفق: ${err.detail ?? res.statusText}`);
        return;
      }
      const runSummary: MappingRunSummary = await res.json();
      setMappingRuns((prev) => ({ ...prev, [datasetId]: runSummary }));

      // Sprint 2 Part 4: read the Preview endpoint (joins mapping results +
      // validation-profile sample values + review history) instead of the
      // raw Part 3 results list.
      const previewRes = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL}/api/v1/projects/${params.projectId}/schema-mapping-runs/${runSummary.schema_mapping_run_id}/preview`,
        { headers: { Authorization: `Bearer ${session.access_token}` } }
      );
      const preview: { fields: MappingResult[] } = await previewRes.json();
      setMappingResults((prev) => ({ ...prev, [datasetId]: preview.fields }));
      setStatus("");
    } catch (err) {
      setStatus(`تطبیق ناموفق: ${String(err)}`);
    }
  }

  async function refreshPreview(datasetId: string, runId: string, session: { access_token: string }) {
    const previewRes = await fetch(
      `${process.env.NEXT_PUBLIC_API_URL}/api/v1/projects/${params.projectId}/schema-mapping-runs/${runId}/preview`,
      { headers: { Authorization: `Bearer ${session.access_token}` } }
    );
    const preview: { fields: MappingResult[] } = await previewRes.json();
    setMappingResults((prev) => ({ ...prev, [datasetId]: preview.fields }));
  }

  async function handleMaterialize(datasetId: string) {
    setStatus("در حال انتقال فقط Mappingهای تأییدشده به Canonical ...");
    const { data: { session } } = await supabase.auth.getSession();
    if (!session) {
      setStatus("ابتدا وارد حساب کاربری شوید.");
      return;
    }
    try {
      const res = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL}/api/v1/projects/${params.projectId}/datasets/${datasetId}/materialize`,
        { method: "POST", headers: { Authorization: `Bearer ${session.access_token}` } }
      );
      const payload = await res.json().catch(() => ({}));
      if (!res.ok) {
        setStatus(`Materialization انجام نشد: ${payload.detail ?? res.statusText}`);
        return;
      }
      setStatus(payload.idempotent ? "این Dataset قبلاً Materialize شده و دوباره درج نشد." : "Materialization با موفقیت ثبت شد.");
      await refresh();
    } catch (err) {
      setStatus(`Materialization ناموفق: ${String(err)}`);
    }
  }

  // Sprint 2 Part 4: every decision is an independent, append-only review
  // EVENT (POST .../review) -- never a mutation of the mapping result
  // itself. `override` is only sent for an explicit Human Override
  // (directive §16-17) and only alongside "approve".
  async function handleReviewDecision(
    datasetId: string,
    resultId: string,
    decision: "approve" | "reject",
    override?: string
  ) {
    const {
      data: { session },
    } = await supabase.auth.getSession();
    if (!session) {
      setStatus("ابتدا وارد حساب کاربری شوید.");
      return;
    }
    const res = await fetch(
      `${process.env.NEXT_PUBLIC_API_URL}/api/v1/projects/${params.projectId}/schema-mapping-results/${resultId}/review`,
      {
        method: "POST",
        headers: { Authorization: `Bearer ${session.access_token}`, "Content-Type": "application/json" },
        body: JSON.stringify({ decision, canonical_field_override: override ?? null }),
      }
    );
    if (!res.ok) {
      setStatus("این عملیات مجاز نیست (فقط ویرایشگر/مالک می‌تواند تأیید یا رد کند).");
      return;
    }
    const runId = mappingRuns[datasetId]?.schema_mapping_run_id;
    if (runId) await refreshPreview(datasetId, runId, session);
  }

  return (
    <main style={{ padding: "2rem", fontFamily: "sans-serif" }} dir="rtl">
      <h1>داده‌های پروژه</h1>

      <section style={{ marginTop: "1.5rem" }}>
        <h2>گزارش پروژه / یادداشت / تصویر</h2>
        <input type="file" onChange={(e) => handleUpload(e, "document")} />
        <ul>
          {documents.map((d) => (
            <li key={d.id}>
              {d.file_name} — {DOCUMENT_LABELS[d.document_type ?? "other"] ?? "سایر داده‌ها"}
              {d.file_size ? ` — ${(d.file_size / 1024).toFixed(1)} KB` : ""}
            </li>
          ))}
        </ul>
      </section>

      <section style={{ marginTop: "1.5rem" }}>
        <h2>فایل نمونه‌ها / حفاری (CSV, Excel)</h2>
        <p style={{ color: "#666", fontSize: "0.9em" }}>در این بخش CSV، XLSX و XLS پشتیبانی می‌شوند. KML/KMZ، GeoJSON، SHP و GPKG هنوز در پیاده‌سازی فعلی فعال نیستند.</p>
        <input type="file" accept=".csv,.xlsx,.xls" onChange={(e) => handleUpload(e, "dataset")} />
        <ul>
          {datasets.map((d) => {
            const result = validationResults[d.id];
            return (
              <li key={d.id} style={{ marginBottom: "0.75rem" }}>
                {d.file_name} — {DATASET_LABELS[d.dataset_type ?? "other"] ?? "سایر داده‌ها"}
                {d.file_size ? ` — ${(d.file_size / 1024).toFixed(1)} KB` : ""}
                <button style={{ marginRight: "0.5rem" }} onClick={() => handleValidate(d.id)}>
                  بررسی داده
                </button>
                {result && (
                  <div style={{ marginTop: "0.25rem", paddingRight: "1rem" }}>
                    <div>{STATUS_LABELS[result.status]}</div>
                    <div>
                      {result.summary.counts.error} خطا، {result.summary.counts.warning} هشدار،{" "}
                      {result.summary.counts.info} نکته‌ی اطلاعاتی
                    </div>
                    <button style={{ marginTop: "0.25rem" }} onClick={() => handleMap(d.id)}>
                      تطبیق فیلدها با مدل استاندارد
                    </button>
                  </div>
                )}
                {datasetStatuses[d.id] && (
                  <div style={{ marginTop: "0.5rem", padding: "0.5rem", background: "#f7faf9", border: "1px solid #dfe9e4" }}>
                    <strong>مسیر پردازش:</strong>{" "}
                    {[
                      ["ثبت فایل", datasetStatuses[d.id].upload],
                      ["اعتبارسنجی", datasetStatuses[d.id].validation?.status ?? "انجام نشده"],
                      ["Mapping", datasetStatuses[d.id].mapping?.status ?? "انجام نشده"],
                      ["Materialization", datasetStatuses[d.id].materialization?.status ?? "انجام نشده"],
                    ].map(([label, value]) => <span key={label} style={{ marginRight: "0.7rem" }}>{label}: {value}</span>)}
                    <button style={{ marginRight: "0.7rem" }} onClick={() => handleMaterialize(d.id)} disabled={datasetStatuses[d.id].materialization?.status === "completed"}>
                      انتقال Mappingهای تأییدشده
                    </button>
                  </div>
                )}
                {mappingResults[d.id] && (
                  <div style={{ marginTop: "0.5rem", paddingRight: "1rem" }}>
                    <button onClick={() => setShowTechnical((p) => ({ ...p, [d.id]: !p[d.id] }))}>
                      {showTechnical[d.id] ? "پنهان کردن جزئیات فنی" : "نمایش جزئیات فنی"}
                    </button>
                    <table style={{ marginTop: "0.5rem", borderCollapse: "collapse", width: "100%" }}>
                      <thead>
                        <tr>
                          <th style={{ textAlign: "right", borderBottom: "1px solid #ccc" }}>ستون منبع</th>
                          <th style={{ textAlign: "right", borderBottom: "1px solid #ccc" }}>نمونه مقدار</th>
                          <th style={{ textAlign: "right", borderBottom: "1px solid #ccc" }}>معنای GeoNerva</th>
                          <th style={{ textAlign: "right", borderBottom: "1px solid #ccc" }}>واحد</th>
                          <th style={{ textAlign: "right", borderBottom: "1px solid #ccc" }}>اطمینان</th>
                          <th style={{ textAlign: "right", borderBottom: "1px solid #ccc" }}>وضعیت</th>
                          <th style={{ textAlign: "right", borderBottom: "1px solid #ccc" }}>اقدام</th>
                        </tr>
                      </thead>
                      <tbody>
                        {mappingResults[d.id].map((r) => {
                          const key = `${d.id}:${r.schema_mapping_result_id}`;
                          const isAmbiguous = r.canonical_field === null;
                          const chosenOverride = overrideChoice[key];
                          // UX Rule (directive §16): for an ambiguous field,
                          // Approve is disabled until the human explicitly
                          // picks a canonical field -- the engine never
                          // guesses this on its own.
                          const canApprove = !isAmbiguous || Boolean(chosenOverride);
                          return (
                            <tr key={r.schema_mapping_result_id}>
                              <td>{r.source_field}</td>
                              <td style={{ fontSize: "0.85em", color: "#555" }}>
                                {r.sample_values.slice(0, 3).join(", ") || "—"}
                              </td>
                              <td>
                                {isAmbiguous ? (
                                  <select
                                    value={chosenOverride ?? ""}
                                    onChange={(e) => setOverrideChoice((p) => ({ ...p, [key]: e.target.value }))}
                                  >
                                    <option value="">نامشخص — انتخاب کنید</option>
                                    {CANONICAL_FIELD_OPTIONS.map((f) => (
                                      <option key={f} value={f}>
                                        {CANONICAL_FIELD_LABELS_FA[f] ?? f}
                                      </option>
                                    ))}
                                  </select>
                                ) : (
                                  CANONICAL_FIELD_LABELS_FA[r.effective_canonical_field ?? ""] ??
                                  r.effective_canonical_field
                                )}
                                {showTechnical[d.id] && (
                                  <div style={{ fontSize: "0.8em", color: "#666" }}>
                                    {r.canonical_field ?? "—"} · {r.reason}
                                  </div>
                                )}
                              </td>
                              <td>{r.source_unit ?? "—"}</td>
                              <td>{CONFIDENCE_LABELS_FA[r.confidence]}</td>
                              <td>
                                {MAPPING_STATUS_LABELS_FA[r.status]}
                                {r.latest_review?.reason && (
                                  <div style={{ fontSize: "0.8em", color: "#666" }}>{r.latest_review.reason}</div>
                                )}
                              </td>
                              <td>
                                <button
                                  disabled={!canApprove}
                                  onClick={() =>
                                    handleReviewDecision(
                                      d.id,
                                      r.schema_mapping_result_id,
                                      "approve",
                                      isAmbiguous ? chosenOverride : undefined
                                    )
                                  }
                                >
                                  تأیید
                                </button>
                                <button
                                  onClick={() => handleReviewDecision(d.id, r.schema_mapping_result_id, "reject")}
                                >
                                  رد
                                </button>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      </section>

      {status && <p style={{ marginTop: "1rem" }}>{status}</p>}
    </main>
  );
}
