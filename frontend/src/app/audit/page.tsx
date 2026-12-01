"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, ShieldCheck, Download } from "lucide-react";
import { apiFetch } from "@/lib/api";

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

  const apiBase = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <div className="flex items-center justify-between">
        <Link href="/" className="inline-flex items-center gap-1.5 text-sm font-medium text-blue-700 hover:underline">
          <ArrowLeft className="h-4 w-4" /> Back to Home
        </Link>
        <h1 className="text-xl font-bold text-slate-900">Audit & Compliance (Hash-Chained Log)</h1>
      </div>

      {error && <div className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</div>}

      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={verifyChain}
          className="inline-flex items-center gap-2 rounded-md bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800"
        >
          <ShieldCheck className="h-4 w-4" /> Verify Hash Chain Integrity
        </button>
        <a
          href={`${apiBase}/api/v1/audit/export`}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <Download className="h-4 w-4" /> Export CSV
        </a>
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
