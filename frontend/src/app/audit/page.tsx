"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, ShieldCheck, Download, LogOut } from "lucide-react";
import { apiFetch, downloadWithAuth } from "@/lib/api";

interface AuditEntry {
  id: string;
  timestamp: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  hash: string;
  prev_hash: string | null;
}

interface ChainStatus {
  valid: boolean;
  entries_checked: number;
  message: string;
}

export default function AuditConsolePage() {
  const [token, setToken] = useState("");
  const [logs, setLogs] = useState<AuditEntry[]>([]);
  const [chainStatus, setChainStatus] = useState<ChainStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const saved = localStorage.getItem("sf_token") || "";
    setToken(saved);
    if (!saved) return;

    apiFetch<AuditEntry[]>("/audit/logs", {}, saved)
      .then(setLogs)
      .catch((e) => setError(e.message));
  }, []);

  async function verifyChain() {
    if (!token) return;
    setError(null);
    try {
      const res = await apiFetch<ChainStatus>("/audit/verify-chain", {}, token);
      setChainStatus(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Chain verification failed");
    }
  }

  async function exportCsv() {
    if (!token) return;
    setError(null);
    try {
      await downloadWithAuth("/audit/export", "scholarflow-audit-logs.csv", token);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Export failed");
    }
  }

  function signOut() {
    localStorage.removeItem("sf_token");
    setToken("");
    setLogs([]);
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/" className="inline-flex items-center gap-1.5 text-sm font-medium text-blue-700 hover:underline">
          <ArrowLeft className="h-4 w-4" /> Back to Home
        </Link>
        <div className="flex items-center gap-3">
          <h1 className="text-xl font-bold text-slate-900">Audit &amp; Compliance (Hash-Chained Log)</h1>
          {token && (
            <button type="button" onClick={signOut} className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50">
              <LogOut className="h-3.5 w-3.5" /> Sign Out
            </button>
          )}
        </div>
      </div>

      {!token && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          Please <Link href="/" className="font-semibold underline">sign in as an Auditor or Admin</Link> to inspect audit logs.
        </div>
      )}

      {error && <div className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</div>}

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={verifyChain}
          disabled={!token}
          className="inline-flex items-center gap-2 rounded-md bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800 disabled:opacity-50"
        >
          <ShieldCheck className="h-4 w-4" /> Verify Hash Chain Integrity
        </button>
        <button
          type="button"
          onClick={exportCsv}
          disabled={!token}
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          <Download className="h-4 w-4" /> Export CSV
        </button>
      </div>

      {chainStatus && (
        <div
          className={`rounded-lg border p-4 text-sm ${
            chainStatus.valid ? "border-emerald-300 bg-emerald-50 text-emerald-900" : "border-red-300 bg-red-50 text-red-900"
          }`}
        >
          <strong>{chainStatus.message}</strong> ({chainStatus.entries_checked} entries checked)
        </div>
      )}

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="w-full border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50 text-slate-700">
              <th className="p-3">Timestamp</th>
              <th className="p-3">Action</th>
              <th className="p-3">Resource</th>
              <th className="p-3">SHA-256 Hash</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {logs.map((log) => (
              <tr key={log.id}>
                <td className="p-3 text-slate-600">{new Date(log.timestamp).toLocaleString()}</td>
                <td className="p-3 font-semibold text-slate-900">{log.action}</td>
                <td className="p-3 text-slate-700">
                  {log.resource_type} {log.resource_id ? `(${log.resource_id.slice(0, 8)}...)` : ""}
                </td>
                <td className="p-3 font-mono text-slate-500">{log.hash.slice(0, 16)}...</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
