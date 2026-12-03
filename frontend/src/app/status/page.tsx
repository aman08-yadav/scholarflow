"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { StatusChip } from "@/components/StatusChip";

const API_BASE =
  process.env.NEXT_PUBLIC_FORCE_DIRECT_API === "true"
    ? (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "")
    : "";

export default function StatusPage() {
  const [data, setData] = useState<{ status: string; checks: Record<string, string> } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checkedAt, setCheckedAt] = useState("");

  async function refresh() {
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/ready`);
      const json = await res.json();
      setData(json);
      setCheckedAt(new Date().toLocaleTimeString());
    } catch {
      setError("Backend is waking up or unreachable.");
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  return (
    <main className="mx-auto max-w-2xl space-y-6 px-4 py-8">
      <div className="flex items-center justify-between">
        <Link href="/" className="inline-flex items-center gap-1.5 text-sm text-blue-700 hover:underline">
          <ArrowLeft className="h-4 w-4" /> Back to Home
        </Link>
        <button type="button" onClick={refresh} className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50">
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>
      <h1 className="text-2xl font-bold text-slate-900">ScholarFlow Public System Status</h1>
      <p className="text-xs text-slate-600">
        External 24/7 UptimeRobot Public Status Page:{" "}
        <a href="https://stats.uptimerobot.com/S1C13JotWo" target="_blank" rel="noreferrer" className="font-semibold text-blue-700 hover:underline">
          https://stats.uptimerobot.com/S1C13JotWo
        </a>
      </p>
      {error && <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">{error}</div>}
      {data && (
        <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-slate-900">Overall Status</span>
            <StatusChip status={data.status === "ready" ? "PASS" : "NEEDS_REVIEW"} />
          </div>
          <div className="divide-y divide-slate-100 text-sm">
            {Object.entries(data.checks).map(([k, v]) => (
              <div key={k} className="flex items-center justify-between py-2.5">
                <span className="capitalize text-slate-700">{k}</span>
                <span className={v === "ok" ? "font-semibold text-emerald-700" : "font-medium text-amber-700"}>{v}</span>
              </div>
            ))}
          </div>
          <p className="text-xs text-slate-500">Last checked: {checkedAt}</p>
        </section>
      )}
    </main>
  );
}
