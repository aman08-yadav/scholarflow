"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, CheckCircle, XCircle, HelpCircle, LogOut } from "lucide-react";
import { DisclaimerBanner } from "@/components/DisclaimerBanner";
import { StatusChip } from "@/components/StatusChip";
import { apiFetch } from "@/lib/api";

interface Application {
  id: string;
  applicant_id: string;
  status: string;
  submitted_at: string | null;
}

interface DocumentItem {
  id: string;
  original_filename: string;
  status: string;
}

interface ExtractedField {
  id: string;
  field_name: string;
  field_value: string | null;
  corrected_value: string | null;
  confidence: number;
}

interface ConsistencyCheck {
  id: string;
  check_type: string;
  status: string;
  field_a_value: string | null;
  field_b_value: string | null;
  reason: string;
}

interface Evaluation {
  outcome: string;
  summary_text: string | null;
}

export default function ReviewerWorkspacePage() {
  const [token, setToken] = useState("");
  const [queue, setQueue] = useState<Application[]>([]);
  const [selected, setSelected] = useState<Application | null>(null);
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [previews, setPreviews] = useState<Record<string, string>>({});
  const [fields, setFields] = useState<Record<string, ExtractedField[]>>({});
  const [checks, setChecks] = useState<ConsistencyCheck[]>([]);
  const [evaluation, setEvaluation] = useState<Evaluation | null>(null);
  const [reason, setReason] = useState("");
  const [requiresSecond, setRequiresSecond] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const saved = localStorage.getItem("sf_token") || "";
    setToken(saved);
    if (!saved) return;
    apiFetch<Application[]>("/reviews/queue", {}, saved)
      .then((data) => {
        setQueue(data);
        if (data[0]) setSelected(data[0]);
      })
      .catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    if (!token || !selected) return;
    setDocs([]);
    setPreviews({});
    setFields({});
    setChecks([]);
    setEvaluation(null);

    apiFetch<DocumentItem[]>(`/applications/${selected.id}/documents`, {}, token)
      .then(async (docList) => {
        setDocs(docList);
        const fMap: Record<string, ExtractedField[]> = {};
        const pMap: Record<string, string> = {};
        for (const d of docList) {
          fMap[d.id] = await apiFetch<ExtractedField[]>(`/documents/${d.id}/fields`, {}, token).catch(() => []);
          const prev = await apiFetch<{ url: string }>(`/documents/${d.id}/preview-url`, {}, token).catch(() => null);
          if (prev?.url) pMap[d.id] = prev.url;
        }
        setFields(fMap);
        setPreviews(pMap);
      })
      .catch(() => {});

    apiFetch<ConsistencyCheck[]>(`/applications/${selected.id}/checks`, {}, token)
      .then(setChecks)
      .catch(() => {});
    apiFetch<Evaluation | null>(`/applications/${selected.id}/evaluation`, {}, token)
      .then(setEvaluation)
      .catch(() => {});
  }, [token, selected]);

  async function decide(decision: "APPROVED" | "REJECTED" | "REQUEST_MORE_INFO") {
    if (!selected || !token || reason.trim().length < 5) {
      setError("Please enter a mandatory reason (min 5 characters).");
      return;
    }
    setError(null);
    try {
      await apiFetch(
        `/reviews/${selected.id}/decide`,
        {
          method: "POST",
          body: JSON.stringify({ decision, reason, requires_second_review: requiresSecond }),
        },
        token
      );
      setMessage(`Decision ${decision} recorded.`);
      setReason("");
      const updated = await apiFetch<Application[]>("/reviews/queue", {}, token);
      setQueue(updated);
      setSelected(updated[0] || null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to record decision");
    }
  }

  function signOut() {
    localStorage.removeItem("sf_token");
    setToken("");
    setQueue([]);
    setSelected(null);
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/" className="inline-flex items-center gap-1.5 text-sm font-medium text-blue-700 hover:underline">
          <ArrowLeft className="h-4 w-4" /> Back to Home
        </Link>
        <div className="flex items-center gap-3">
          <h1 className="text-xl font-bold text-slate-900">Reviewer Workspace (Human-in-the-Loop)</h1>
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
          Please <Link href="/" className="font-semibold underline">sign in as a Reviewer or Admin</Link> to inspect the review queue.
        </div>
      )}

      {error && <div className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {message && <div className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">{message}</div>}

      <div className="grid gap-6 md:grid-cols-3">
        {/* Queue */}
        <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <h2 className="mb-3 text-sm font-semibold text-slate-900">Review Queue ({queue.length})</h2>
          {queue.length === 0 ? (
            <p className="text-xs text-slate-500">No applications pending review.</p>
          ) : (
            <ul className="space-y-2">
              {queue.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => setSelected(item)}
                    className={`w-full rounded-lg border p-3 text-left text-xs ${
                      selected?.id === item.id ? "border-blue-600 bg-blue-50" : "border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    <div className="font-mono font-medium text-slate-800">{item.id.slice(0, 12)}...</div>
                    <div className="mt-1.5"><StatusChip status={item.status} /></div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Side-by-side detail */}
        <section className="md:col-span-2 rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-5">
          {!selected ? (
            <p className="text-sm text-slate-500">Select an application from the queue to inspect documents and decide.</p>
          ) : (
            <>
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <div>
                  <h2 className="text-base font-semibold text-slate-900">Application {selected.id.slice(0, 8)}</h2>
                  <p className="text-xs text-slate-500">Submitted: {selected.submitted_at ? new Date(selected.submitted_at).toLocaleString() : "Draft"}</p>
                </div>
                <StatusChip status={selected.status} />
              </div>

              {evaluation && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                  <span><strong>Advisory Eligibility:</strong> {evaluation.summary_text || ""}</span>
                  <StatusChip status={evaluation.outcome} />
                </div>
              )}

              {checks.length > 0 && (
                <div className="space-y-1.5">
                  <h3 className="text-sm font-semibold text-slate-800">Consistency Checks</h3>
                  <div className="space-y-1">
                    {checks.map((c) => (
                      <div key={c.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-slate-50 px-3 py-2 text-xs">
                        <span><strong>{c.check_type}:</strong> {c.reason}</span>
                        <StatusChip status={c.status} />
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="space-y-4">
                <h3 className="text-sm font-semibold text-slate-800">Uploaded Documents &amp; Extracted Fields</h3>
                {docs.map((doc) => (
                  <div key={doc.id} className="rounded-lg border border-slate-200 p-3 space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-medium text-slate-900">{doc.original_filename}</span>
                      <StatusChip status={doc.status} />
                    </div>
                    <div className="grid gap-3 md:grid-cols-2">
                      {previews[doc.id] && (
                        <div className="overflow-hidden rounded border border-slate-200 bg-slate-100">
                          {doc.original_filename.toLowerCase().endsWith(".pdf") ? (
                            <iframe src={previews[doc.id]} title={doc.original_filename} className="h-56 w-full bg-white" />
                          ) : (
                            /* eslint-disable-next-line @next/next/no-img-element */
                            <img src={previews[doc.id]} alt={doc.original_filename} className="max-h-56 w-full object-contain" />
                          )}
                        </div>
                      )}
                      <div className="grid gap-2 content-start">
                        {(fields[doc.id] || []).map((f) => (
                          <div key={f.id} className="rounded bg-slate-50 p-2 text-xs">
                            <div className="flex justify-between text-slate-500">
                              <span>{f.field_name}</span>
                              <span className={f.confidence < 0.7 ? "text-amber-700 font-semibold" : "text-emerald-700"}>
                                {(f.confidence * 100).toFixed(0)}%
                              </span>
                            </div>
                            <div className="mt-0.5 font-medium text-slate-900">
                              {f.corrected_value || f.field_value || "—"}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                ))}
              </div>

              <div className="border-t border-slate-200 pt-4 space-y-3">
                <h3 className="text-sm font-semibold text-slate-900">Human Reviewer Decision</h3>
                <textarea
                  rows={3}
                  placeholder="Enter mandatory decision reasoning..."
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  className="w-full rounded-md border border-slate-300 p-2.5 text-sm"
                />
                <label className="flex items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={requiresSecond}
                    onChange={(e) => setRequiresSecond(e.target.checked)}
                  />
                  Require four-eyes second reviewer confirmation
                </label>

                <div className="flex flex-wrap gap-2.5">
                  <button
                    type="button"
                    onClick={() => decide("APPROVED")}
                    className="inline-flex items-center gap-1.5 rounded-md bg-emerald-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-800"
                  >
                    <CheckCircle className="h-4 w-4" /> Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => decide("REQUEST_MORE_INFO")}
                    className="inline-flex items-center gap-1.5 rounded-md bg-amber-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-amber-700"
                  >
                    <HelpCircle className="h-4 w-4" /> Request More Info
                  </button>
                  <button
                    type="button"
                    onClick={() => decide("REJECTED")}
                    className="inline-flex items-center gap-1.5 rounded-md bg-red-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-red-800"
                  >
                    <XCircle className="h-4 w-4" /> Reject
                  </button>
                </div>
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
