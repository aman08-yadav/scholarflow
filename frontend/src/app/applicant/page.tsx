"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Bell,
  CheckSquare,
  Download,
  Eye,
  LogOut,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Trash2,
  Upload,
} from "lucide-react";
import { DisclaimerBanner } from "@/components/DisclaimerBanner";
import { StatusChip } from "@/components/StatusChip";
import { ApiError, apiFetch, downloadWithAuth } from "@/lib/api";

interface Scheme {
  id: string;
  name: string;
  description: string | null;
}

interface Application {
  id: string;
  scholarship_scheme_id: string;
  status: string;
  created_at: string;
}

interface DocumentItem {
  id: string;
  original_filename: string;
  status: string;
  quality_score: number | null;
}

interface JobStatusInfo {
  document_status: string;
  job_status: string;
  queue_position: number;
  estimated_wait_seconds: number;
  retake_guidance: string | null;
  error_message: string | null;
  quality_score?: number | null;
}

interface ExtractedField {
  id: string;
  field_name: string;
  field_value: string | null;
  corrected_value: string | null;
  confidence: number;
  bbox_json: { x: number; y: number; width: number; height: number } | null;
}

interface ConsistencyCheck {
  id: string;
  check_type: string;
  status: string;
  field_a_name: string;
  field_a_value: string | null;
  field_b_name: string;
  field_b_value: string | null;
  reason: string;
  disclaimer: string;
}

interface EvaluationRule {
  rule_name: string;
  rule_description: string | null;
  threshold: string | null;
  applicant_value: string | null;
  field_confidence: number | null;
  verification_status: string | null;
  result: string;
  reason: string | null;
}

interface Evaluation {
  id: string;
  outcome: string;
  summary_text: string | null;
  rule_results: EvaluationRule[];
}

export default function ApplicantPortalPage() {
  const [token, setToken] = useState("");
  const [schemes, setSchemes] = useState<Scheme[]>([]);
  const [selectedScheme, setSelectedScheme] = useState("");
  const [applications, setApplications] = useState<Application[]>([]);
  const [activeApp, setActiveApp] = useState<Application | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [jobMap, setJobMap] = useState<Record<string, JobStatusInfo>>({});
  const [inspectedDoc, setInspectedDoc] = useState<DocumentItem | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [fields, setFields] = useState<ExtractedField[]>([]);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [checks, setChecks] = useState<ConsistencyCheck[]>([]);
  const [verifyOut, setVerifyOut] = useState<Record<string, unknown> | null>(null);
  const [evaluation, setEvaluation] = useState<Evaluation | null>(null);
  const [notifications, setNotifications] = useState<Array<{ id: string; subject: string; body: string }>>([]);
  const [uploading, setUploading] = useState(false);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  function signOut() {
    localStorage.removeItem("sf_token");
    setToken("");
    setApplications([]);
    setActiveApp(null);
    setDocuments([]);
    setInspectedDoc(null);
    setChecks([]);
    setEvaluation(null);
    setVerifyOut(null);
    setNotifications([]);
  }

  useEffect(() => {
    const saved = localStorage.getItem("sf_token") || "";
    setToken(saved);
    apiFetch<Scheme[]>("/scholarships")
      .then((data) => {
        setSchemes(data);
        if (data[0]) setSelectedScheme(data[0].id);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!token) return;
    apiFetch<Application[]>("/applications", {}, token)
      .then((apps) => {
        setApplications(apps);
        if (apps[0]) setActiveApp(apps[0]);
      })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) {
          signOut();
          setError("Session expired. Please sign in or start Try Demo Mode on the Home page.");
        } else {
          setError(e.message);
        }
      });
    apiFetch<Array<{ id: string; subject: string; body: string }>>("/support/notifications", {}, token)
      .then(setNotifications)
      .catch(() => {});
  }, [token]);

  useEffect(() => {
    if (!token || !activeApp) return;
    setInspectedDoc(null);
    setPreviewUrl(null);
    setFields([]);
    setVerifyOut(null);
    setChecks([]);
    setEvaluation(null);

    apiFetch<DocumentItem[]>(`/applications/${activeApp.id}/documents`, {}, token)
      .then(setDocuments)
      .catch(() => {});
    apiFetch<ConsistencyCheck[]>(`/applications/${activeApp.id}/checks`, {}, token)
      .then(setChecks)
      .catch(() => {});
    apiFetch<Evaluation | null>(`/applications/${activeApp.id}/evaluation`, {}, token)
      .then((ev) => {
        if (ev) setEvaluation(ev);
      })
      .catch(() => {});
  }, [token, activeApp]);

  // Poll QUEUED / PROCESSING documents sequentially (prevents overlapping polls during 0.1 vCPU OCR)
  const pendingIdsKey = documents
    .filter((d) => ["QUEUED_OCR", "PROCESSING", "UPLOADED"].includes(d.status))
    .map((d) => d.id)
    .join(",");

  useEffect(() => {
    if (!token || !pendingIdsKey) return;
    const ids = pendingIdsKey.split(",");
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;

    async function pollOnce() {
      const updates: Record<string, JobStatusInfo> = {};
      let anyTerminal = false;
      for (const docId of ids) {
        if (cancelled) return;
        try {
          const info = await apiFetch<JobStatusInfo>(`/documents/${docId}/job-status`, {}, token);
          updates[docId] = info;
          if (info.job_status === "DONE" || info.job_status === "FAILED" || !["QUEUED_OCR", "PROCESSING", "UPLOADED"].includes(info.document_status)) {
            anyTerminal = true;
          }
        } catch {
          // ignore transient poll failure
        }
      }
      if (cancelled) return;
      if (Object.keys(updates).length > 0) {
        setJobMap((prev) => ({ ...prev, ...updates }));
        setDocuments((prev) =>
          prev.map((d) => {
            const u = updates[d.id];
            if (!u) return d;
            return {
              ...d,
              status: u.document_status || d.status,
              quality_score: u.quality_score ?? d.quality_score,
            };
          })
        );
      }
      if (anyTerminal && activeApp) {
        const refreshed = await apiFetch<DocumentItem[]>(`/applications/${activeApp.id}/documents`, {}, token).catch(() => null);
        if (!cancelled && refreshed) setDocuments(refreshed);
      }
      if (!cancelled) {
        timer = setTimeout(pollOnce, 2500);
      }
    }

    timer = setTimeout(pollOnce, 1800);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [token, pendingIdsKey, activeApp]);

  async function createApplication() {
    if (!selectedScheme || !token) return;
    setError(null);
    try {
      const app = await apiFetch<Application>(
        "/applications",
        { method: "POST", body: JSON.stringify({ scholarship_scheme_id: selectedScheme }) },
        token
      );
      setApplications((prev) => [app, ...prev]);
      setActiveApp(app);
      setStatusMsg("Application created.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create application");
    }
  }

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file || !activeApp || !token) return;
    setError(null);
    setUploading(true);
    const formData = new FormData();
    formData.append("file", file);
    formData.append("application_id", activeApp.id);

    try {
      const doc = await apiFetch<DocumentItem>("/documents/upload", { method: "POST", body: formData }, token);
      setDocuments((prev) => [...prev, doc]);
      setStatusMsg(`Uploaded ${doc.original_filename} — queued for OCR.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  async function reprocessDocument(docId: string) {
    if (!token || !activeApp) return;
    setError(null);
    try {
      await apiFetch(`/documents/${docId}/reprocess`, { method: "POST" }, token);
      const refreshed = await apiFetch<DocumentItem[]>(`/applications/${activeApp.id}/documents`, {}, token);
      setDocuments(refreshed);
      setStatusMsg("Document re-queued for OCR.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reprocess failed");
    }
  }

  async function inspectDocument(doc: DocumentItem) {
    if (!token) return;
    setInspectedDoc(doc);
    setError(null);
    try {
      const [prevRes, fieldList, jobInfo] = await Promise.all([
        apiFetch<{ url: string }>(`/documents/${doc.id}/preview-url`, {}, token),
        apiFetch<ExtractedField[]>(`/documents/${doc.id}/fields`, {}, token),
        apiFetch<JobStatusInfo>(`/documents/${doc.id}/job-status`, {}, token),
      ]);
      setPreviewUrl(prevRes.url);
      setFields(fieldList);
      setJobMap((prev) => ({ ...prev, [doc.id]: jobInfo }));
      const editInit: Record<string, string> = {};
      for (const f of fieldList) editInit[f.id] = f.corrected_value || f.field_value || "";
      setEdits(editInit);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load document inspector");
    }
  }

  async function saveCorrection(fieldId: string) {
    if (!inspectedDoc || !token) return;
    try {
      const updated = await apiFetch<ExtractedField>(
        `/documents/${inspectedDoc.id}/fields/${fieldId}`,
        { method: "PUT", body: JSON.stringify({ corrected_value: edits[fieldId], reason: "Applicant correction" }) },
        token
      );
      setFields((prev) => prev.map((f) => (f.id === fieldId ? updated : f)));
      setStatusMsg(`Saved correction for ${updated.field_name} (audit-logged).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Correction failed");
    }
  }

  async function verifyDocument(docId: string, providerName: string) {
    if (!token) return;
    try {
      const res = await apiFetch<Record<string, unknown>>(`/documents/${docId}/verify?provider_name=${providerName}`, { method: "POST" }, token);
      setVerifyOut(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed");
    }
  }

  async function runConsistencyChecks() {
    if (!activeApp || !token) return;
    setError(null);
    setBusyAction("checks");
    try {
      const res = await apiFetch<ConsistencyCheck[]>(`/applications/${activeApp.id}/run-checks`, { method: "POST" }, token);
      setChecks(res);
      setStatusMsg(`Ran ${res.length} consistency checks.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Consistency checks failed");
    } finally {
      setBusyAction(null);
    }
  }

  async function runEvaluation() {
    if (!activeApp || !token) return;
    setError(null);
    setBusyAction("evaluate");
    try {
      const res = await apiFetch<Evaluation>(`/applications/${activeApp.id}/evaluate`, { method: "POST" }, token);
      setEvaluation(res);
      setStatusMsg("Explainable eligibility evaluation complete.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Evaluation failed");
    } finally {
      setBusyAction(null);
    }
  }

  async function downloadPdfReport() {
    if (!activeApp || !token) return;
    setError(null);
    setBusyAction("report");
    try {
      await downloadWithAuth(
        `/applications/${activeApp.id}/evaluation/report`,
        `eligibility-report-${activeApp.id.slice(0, 8)}.pdf`,
        token
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Report download failed");
    } finally {
      setBusyAction(null);
    }
  }

  async function submitApplication() {
    if (!activeApp || !token) return;
    try {
      const updated = await apiFetch<Application>(`/applications/${activeApp.id}/submit`, { method: "POST" }, token);
      setActiveApp(updated);
      setStatusMsg("Application submitted for human review.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submit failed");
    }
  }

  async function appealApplication() {
    if (!activeApp || !token) return;
    try {
      const updated = await apiFetch<Application>(`/applications/${activeApp.id}/appeal`, { method: "POST" }, token);
      setActiveApp(updated);
      setStatusMsg("Appeal / re-review requested.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Appeal failed");
    }
  }

  async function downloadMyData() {
    if (!token) return;
    try {
      const data = await apiFetch<Record<string, unknown>>("/privacy/my-data", {}, token);
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "my-scholarflow-data.json";
      a.click();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed");
    }
  }

  async function deleteMyData() {
    if (!token) return;
    try {
      const res = await apiFetch<{ files_deleted: number }>("/privacy/deletion-request", {
        method: "POST",
        body: JSON.stringify({ reason: "Applicant requested deletion" }),
      }, token);
      setDocuments([]);
      setApplications([]);
      setActiveApp(null);
      setStatusMsg(`Deleted ${res.files_deleted} files from storage and marked records deleted.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Deletion failed");
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/" className="inline-flex items-center gap-1.5 text-sm font-medium text-blue-700 hover:underline">
          <ArrowLeft className="h-4 w-4" /> Back to Home
        </Link>
        <div className="flex items-center gap-3">
          <h1 className="text-xl font-bold text-slate-900">Applicant Portal</h1>
          {token && (
            <button type="button" onClick={signOut} className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50">
              <LogOut className="h-3.5 w-3.5" /> Sign Out
            </button>
          )}
        </div>
      </div>

      <DisclaimerBanner />

      {!token && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          Please <Link href="/" className="font-semibold underline">sign in or click Try Demo Mode on the Home page</Link> first.
        </div>
      )}

      {error && <div role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {statusMsg && <div role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">{statusMsg}</div>}

      {/* Application selector */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">1. Scholarship Application</h2>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <label htmlFor="scheme-select" className="sr-only">Scholarship Scheme</label>
          <select
            id="scheme-select"
            value={selectedScheme}
            onChange={(e) => setSelectedScheme(e.target.value)}
            className="rounded-md border border-slate-300 px-3 py-2 text-sm"
          >
            {schemes.map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
          <button
            type="button"
            onClick={createApplication}
            className="rounded-md bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800"
          >
            New Application
          </button>
        </div>

        {applications.length > 0 && (
          <div className="mt-4 flex flex-wrap gap-2">
            {applications.map((a) => (
              <button
                key={a.id}
                type="button"
                onClick={() => setActiveApp(a)}
                className={`rounded-lg border px-3 py-2 text-left text-xs ${
                  activeApp?.id === a.id ? "border-blue-600 bg-blue-50" : "border-slate-200"
                }`}
              >
                <div className="font-mono text-slate-700">{a.id.slice(0, 8)}...</div>
                <div className="mt-1"><StatusChip status={a.status} /></div>
              </button>
            ))}
          </div>
        )}
      </section>

      {/* Documents & Live OCR Queue */}
      {activeApp && (
        <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900">2. Documents (Marksheet, ID, Income Certificate)</h2>
              <p className="text-xs text-slate-500">PDF, JPG, PNG, WEBP (max 5 MB, 10 pages, 15 uploads/day)</p>
            </div>
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800">
              <Upload className="h-4 w-4" aria-hidden="true" />
              {uploading ? "Uploading..." : "Upload PDF / Image"}
              <input type="file" disabled={uploading} accept=".pdf,.png,.jpg,.jpeg,.webp" capture="environment" onChange={handleUpload} className="hidden" />
            </label>
          </div>

          {documents.length === 0 ? (
            <p className="text-sm text-slate-500">No documents uploaded yet for this application.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {documents.map((d) => {
                const j = jobMap[d.id];
                return (
                  <li key={d.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
                    <div>
                      <span className="font-medium text-slate-800">{d.original_filename}</span>
                      {j?.retake_guidance && (
                        <p className="text-xs text-slate-500">{j.retake_guidance}</p>
                      )}
                      {j && j.queue_position > 0 && (
                        <p className="text-xs text-blue-700">Queue #{j.queue_position} (~{j.estimated_wait_seconds}s)</p>
                      )}
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      {d.quality_score !== null && (
                        <span className="text-xs text-slate-600">Quality: {(d.quality_score * 100).toFixed(0)}%</span>
                      )}
                      <StatusChip status={d.status} />
                      <button
                        type="button"
                        onClick={() => inspectDocument(d)}
                        className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <Eye className="h-3.5 w-3.5" /> Inspect &amp; Edit
                      </button>
                      <button
                        type="button"
                        onClick={() => verifyDocument(d.id, "mock_provider")}
                        className="rounded border border-amber-300 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-900 hover:bg-amber-100"
                      >
                        Verify (Simulated)
                      </button>
                      <button
                        type="button"
                        onClick={() => verifyDocument(d.id, "qr_verifier")}
                        className="rounded border border-indigo-300 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-900 hover:bg-indigo-100"
                      >
                        Verify QR
                      </button>
                      {(d.status === "FAILED" || j?.job_status === "FAILED") && (
                        <button
                          type="button"
                          onClick={() => reprocessDocument(d.id)}
                          className="inline-flex items-center gap-1 rounded border border-red-300 bg-red-50 px-2.5 py-1 text-xs font-medium text-red-800 hover:bg-red-100"
                        >
                          <RefreshCw className="h-3 w-3" /> Retry OCR
                        </button>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}

          <div className="flex flex-wrap gap-3 pt-2">
            <button
              type="button"
              disabled={busyAction !== null}
              onClick={runConsistencyChecks}
              className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50"
            >
              {busyAction === "checks" ? "Running Checks..." : "Run Consistency Checks"}
            </button>
            <button
              type="button"
              disabled={busyAction !== null}
              onClick={runEvaluation}
              className="inline-flex items-center gap-2 rounded-md bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              <Play className="h-4 w-4" /> {busyAction === "evaluate" ? "Evaluating..." : "Evaluate Eligibility"}
            </button>
            <button
              type="button"
              onClick={submitApplication}
              className="inline-flex items-center gap-2 rounded-md bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800"
            >
              <CheckSquare className="h-4 w-4" /> Submit for Review
            </button>
            <button
              type="button"
              onClick={appealApplication}
              className="inline-flex items-center gap-2 rounded-md border border-amber-400 bg-amber-50 px-4 py-2 text-sm font-medium text-amber-900 hover:bg-amber-100"
            >
              <RotateCcw className="h-4 w-4" /> Appeal / Re-Review
            </button>
          </div>
        </section>
      )}

      {/* Side-by-Side Viewer + Field Correction */}
      {inspectedDoc && (
        <section className="grid gap-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm md:grid-cols-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Document Preview: {inspectedDoc.original_filename}</h3>
            {previewUrl ? (
              <div className="relative mt-3 overflow-hidden rounded-lg border border-slate-200 bg-slate-100">
                {inspectedDoc.original_filename.toLowerCase().endsWith(".pdf") ? (
                  <iframe
                    src={previewUrl}
                    title={`PDF preview of ${inspectedDoc.original_filename}`}
                    className="h-[440px] w-full bg-white"
                  />
                ) : (
                  /* eslint-disable-next-line @next/next/no-img-element */
                  <img src={previewUrl} alt={`Preview of ${inspectedDoc.original_filename}`} className="max-h-[420px] w-full object-contain" />
                )}
              </div>
            ) : (
              <p className="mt-3 text-xs text-slate-500">Loading signed preview...</p>
            )}
          </div>
          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-slate-900">Extracted Fields &amp; Confidence</h3>
            {fields.length === 0 ? (
              <p className="text-xs text-slate-500">No fields extracted yet (OCR may still be running).</p>
            ) : (
              fields.map((f) => (
                <div key={f.id} className="rounded-lg border border-slate-200 p-3 text-xs space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-800">{f.field_name}</span>
                    <span className={f.confidence < 0.7 ? "font-semibold text-amber-700" : "font-semibold text-emerald-700"}>
                      Confidence: {(f.confidence * 100).toFixed(0)}%
                    </span>
                  </div>
                  {f.bbox_json && (
                    <div className="text-[11px] text-slate-500">
                      BBox: x={Math.round(f.bbox_json.x)}, y={Math.round(f.bbox_json.y)}, w={Math.round(f.bbox_json.width)}, h={Math.round(f.bbox_json.height)}
                    </div>
                  )}
                  <div className="flex gap-2">
                    <input
                      type="text"
                      aria-label={`Edit ${f.field_name}`}
                      value={edits[f.id] ?? ""}
                      onChange={(e) => setEdits((prev) => ({ ...prev, [f.id]: e.target.value }))}
                      className="flex-1 rounded border border-slate-300 px-2 py-1 text-xs"
                    />
                    <button
                      type="button"
                      onClick={() => saveCorrection(f.id)}
                      className="rounded bg-blue-700 px-2.5 py-1 text-xs font-medium text-white hover:bg-blue-800"
                    >
                      Save
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </section>
      )}

      {/* Verification Output */}
      {verifyOut && (
        <section className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950">
          <div className="flex items-center gap-2 font-semibold">
            <ShieldAlert className="h-4 w-4" />
            <span>{String(verifyOut.disclaimer || "")}</span>
          </div>
          <pre className="mt-2 overflow-x-auto whitespace-pre-wrap">{JSON.stringify(verifyOut, null, 2)}</pre>
        </section>
      )}

      {/* Consistency Checks */}
      {checks.length > 0 && (
        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Cross-Document Consistency Checks</h2>
          <p className="text-xs text-amber-800">Note: Consistency checks do NOT prove document authenticity.</p>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50">
                  <th className="p-2">Check</th>
                  <th className="p-2">Values Compared</th>
                  <th className="p-2">Status</th>
                  <th className="p-2">Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {checks.map((c) => (
                  <tr key={c.id}>
                    <td className="p-2 font-medium">{c.check_type}</td>
                    <td className="p-2">{c.field_a_value || "—"} vs {c.field_b_value || "—"}</td>
                    <td className="p-2"><StatusChip status={c.status} /></td>
                    <td className="p-2">{c.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Explainable Evaluation */}
      {evaluation && (
        <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <h2 className="text-base font-semibold text-slate-900">3. Explainable Eligibility Recommendation</h2>
              <StatusChip status={evaluation.outcome} />
            </div>
            {activeApp && (
              <button
                type="button"
                disabled={busyAction !== null}
                onClick={downloadPdfReport}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                <Download className="h-3.5 w-3.5" /> {busyAction === "report" ? "Generating PDF..." : "Download PDF Report"}
              </button>
            )}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-700">
                  <th className="p-2.5">Rule</th>
                  <th className="p-2.5">Threshold</th>
                  <th className="p-2.5">Applicant Value</th>
                  <th className="p-2.5">Result</th>
                  <th className="p-2.5">Reasoning</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {evaluation.rule_results.map((r, idx) => (
                  <tr key={idx}>
                    <td className="p-2.5 font-medium text-slate-900">{r.rule_name}</td>
                    <td className="p-2.5 text-slate-600">{r.threshold}</td>
                    <td className="p-2.5 text-slate-800">{r.applicant_value}</td>
                    <td className="p-2.5"><StatusChip status={r.result} /></td>
                    <td className="p-2.5 text-slate-600">{r.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Notifications & DPDP Data Lifecycle */}
      {token && (
        <section className="grid gap-6 md:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Bell className="h-4 w-4" /> Notifications ({notifications.length})
            </h2>
            {notifications.length === 0 ? (
              <p className="mt-2 text-xs text-slate-500">No notifications yet.</p>
            ) : (
              <ul className="mt-2 space-y-2 text-xs">
                {notifications.map((n) => (
                  <li key={n.id} className="rounded bg-slate-50 p-2.5">
                    <div className="font-semibold text-slate-900">{n.subject}</div>
                    <div className="mt-0.5 text-slate-600">{n.body}</div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
            <h2 className="text-sm font-semibold text-slate-900">Your Data &amp; Privacy Controls (DPDP)</h2>
            <p className="text-xs text-slate-600">
              Export all personal data or delete all uploaded documents immediately (files are also auto-deleted after 30 days).
            </p>
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={downloadMyData}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50"
              >
                <Download className="h-3.5 w-3.5" /> Download My Data (JSON)
              </button>
              <button
                type="button"
                onClick={deleteMyData}
                className="inline-flex items-center gap-1.5 rounded-md border border-red-300 bg-red-50 px-3 py-1.5 text-xs font-medium text-red-800 hover:bg-red-100"
              >
                <Trash2 className="h-3.5 w-3.5" /> Delete My Data &amp; Files
              </button>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
