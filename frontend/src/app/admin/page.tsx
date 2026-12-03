"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, LogOut, Play, Plus, ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface AnalyticsData {
  total_users: number;
  total_applications: number;
  total_documents: number;
  applications_by_status: Record<string, number>;
}

interface Scheme {
  id: string;
  name: string;
}

interface RuleSetItem {
  id: string;
  version: number;
  is_active: boolean;
  rules_json: Record<string, unknown>;
  notes: string | null;
}

export default function AdminConsolePage() {
  const [token, setToken] = useState("");
  const [analytics, setAnalytics] = useState<AnalyticsData | null>(null);
  const [providers, setProviders] = useState<Record<string, Record<string, unknown>>>({});
  const [workerHealth, setWorkerHealth] = useState<Record<string, unknown> | null>(null);
  const [schemes, setSchemes] = useState<Scheme[]>([]);
  const [selectedScheme, setSelectedScheme] = useState("");
  const [ruleSets, setRuleSets] = useState<RuleSetItem[]>([]);
  const [ruleJsonText, setRuleJsonText] = useState("");
  const [testRunOut, setTestRunOut] = useState<string | null>(null);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("REVIEWER");
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const saved = localStorage.getItem("sf_token") || "";
    setToken(saved);
    apiFetch<Scheme[]>("/scholarships")
      .then((s) => {
        setSchemes(s);
        if (s[0]) setSelectedScheme(s[0].id);
      })
      .catch(() => {});

    if (!saved) return;
    apiFetch<AnalyticsData>("/admin/analytics", {}, saved).then(setAnalytics).catch((e) => setError(e.message));
    apiFetch<Record<string, Record<string, unknown>>>("/admin/providers/health", {}, saved).then(setProviders).catch(() => {});
    apiFetch<Record<string, unknown>>("/admin/workers/health", {}, saved).then(setWorkerHealth).catch(() => {});
  }, []);

  useEffect(() => {
    if (!selectedScheme) return;
    apiFetch<RuleSetItem[]>(`/scholarships/${selectedScheme}/rule-sets`)
      .then((rs) => {
        setRuleSets(rs);
        if (rs[0]) setRuleJsonText(JSON.stringify(rs[0].rules_json, null, 2));
      })
      .catch(() => {});
  }, [selectedScheme]);

  async function createRuleVersion() {
    if (!token || !selectedScheme) return;
    setError(null);
    try {
      const parsed = JSON.parse(ruleJsonText);
      const created = await apiFetch<RuleSetItem>(
        `/scholarships/${selectedScheme}/rule-sets`,
        { method: "POST", body: JSON.stringify({ rules_json: parsed, notes: "Created via Admin Rule Builder" }) },
        token
      );
      setRuleSets((prev) => [created, ...prev]);
      setMsg(`Created RuleSet v${created.version}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Invalid JSON or permission error");
    }
  }

  async function activateVersion(version: number) {
    if (!token || !selectedScheme) return;
    try {
      await apiFetch(`/scholarships/${selectedScheme}/rule-sets/${version}/activate`, { method: "PUT" }, token);
      const refreshed = await apiFetch<RuleSetItem[]>(`/scholarships/${selectedScheme}/rule-sets`);
      setRuleSets(refreshed);
      setMsg(`Activated RuleSet v${version}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Activation failed");
    }
  }

  async function testRunVersion(version: number) {
    if (!token || !selectedScheme) return;
    try {
      const res = await apiFetch<Record<string, unknown>>(
        `/scholarships/${selectedScheme}/rule-sets/${version}/test-run`,
        {
          method: "POST",
          body: JSON.stringify({
            applicant_data: { extracted_fields: { annual_income: 180000, percentage_cgpa: 75, age: 20 } },
            documents: [{ id: "s1", type: "MARKSHEET" }, { id: "s2", type: "INCOME_CERTIFICATE" }, { id: "s3", type: "AADHAAR" }],
          }),
        },
        token
      );
      setTestRunOut(JSON.stringify(res, null, 2));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Test-run failed");
    }
  }

  async function sendInvite(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    setError(null);
    try {
      await apiFetch("/admin/invitations", {
        method: "POST",
        body: JSON.stringify({ email: inviteEmail, role: inviteRole }),
      }, token);
      setMsg(`Staff invitation sent to ${inviteEmail} (${inviteRole})`);
      setInviteEmail("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send invite");
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/" className="inline-flex items-center gap-1.5 text-sm font-medium text-blue-700 hover:underline">
          <ArrowLeft className="h-4 w-4" /> Back to Home
        </Link>
        <div className="flex items-center gap-3">
          <h1 className="text-xl font-bold text-slate-900">Admin Console</h1>
          {token && (
            <button
              type="button"
              onClick={() => {
                localStorage.removeItem("sf_token");
                setToken("");
                setAnalytics(null);
              }}
              className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <LogOut className="h-3.5 w-3.5" /> Sign Out
            </button>
          )}
        </div>
      </div>

      {!token && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          Sign in as an Admin user to manage rules, staff invitations, and view metrics.
        </div>
      )}
      {error && <div role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {msg && <div role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">{msg}</div>}

      {analytics && (
        <section className="grid gap-4 sm:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="text-xs font-medium text-slate-500">Total Users</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">{analytics.total_users}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="text-xs font-medium text-slate-500">Total Applications</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">{analytics.total_applications}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="text-xs font-medium text-slate-500">Total Documents</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">{analytics.total_documents}</div>
          </div>
        </section>
      )}

      {/* Rule Builder */}
      <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">Configurable Scholarship Rule Builder &amp; Versioning</h2>
        <select
          value={selectedScheme}
          onChange={(e) => setSelectedScheme(e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-1.5 text-sm"
        >
          {schemes.map((s) => (
            <option key={s.id} value={s.id}>{s.name}</option>
          ))}
        </select>

        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-slate-700">Rule DSL JSON</label>
            <textarea
              rows={12}
              value={ruleJsonText}
              onChange={(e) => setRuleJsonText(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 p-2 font-mono text-xs"
            />
            <button
              type="button"
              onClick={createRuleVersion}
              className="mt-2 inline-flex items-center gap-1.5 rounded-md bg-blue-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-800"
            >
              <Plus className="h-3.5 w-3.5" /> Save as New Version
            </button>
          </div>
          <div className="space-y-2">
            <h3 className="text-xs font-semibold text-slate-700">Versions (Activate / Rollback / Test-Run)</h3>
            {ruleSets.map((rs) => (
              <div key={rs.id} className="flex items-center justify-between rounded-lg border border-slate-200 p-2.5 text-xs">
                <div>
                  <span className="font-semibold">v{rs.version}</span> {rs.is_active && <span className="ml-1 rounded bg-emerald-100 px-1.5 py-0.5 text-emerald-800">ACTIVE</span>}
                  <div className="text-slate-500">{rs.notes || "—"}</div>
                </div>
                <div className="flex gap-1.5">
                  <button type="button" onClick={() => testRunVersion(rs.version)} className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 hover:bg-slate-50">
                    <Play className="h-3 w-3" /> Test
                  </button>
                  {!rs.is_active && (
                    <button type="button" onClick={() => activateVersion(rs.version)} className="inline-flex items-center gap-1 rounded bg-emerald-700 px-2 py-1 text-white hover:bg-emerald-800">
                      <ShieldCheck className="h-3 w-3" /> Activate
                    </button>
                  )}
                </div>
              </div>
            ))}
            {testRunOut && (
              <pre className="max-h-48 overflow-auto rounded bg-slate-50 p-2 text-[11px] text-slate-700">{testRunOut}</pre>
            )}
          </div>
        </div>
      </section>

      {/* Staff Invitation */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">Invite Staff (Invitation-Only Onboarding)</h2>
        <form onSubmit={sendInvite} className="mt-3 flex flex-wrap gap-3">
          <input type="email" required placeholder="staff@example.com" value={inviteEmail} onChange={(e) => setInviteEmail(e.target.value)} className="rounded-md border border-slate-300 px-3 py-1.5 text-sm" />
          <select value={inviteRole} onChange={(e) => setInviteRole(e.target.value)} className="rounded-md border border-slate-300 px-3 py-1.5 text-sm">
            <option value="REVIEWER">REVIEWER</option>
            <option value="AUDITOR">AUDITOR</option>
            <option value="ADMIN">ADMIN</option>
          </select>
          <button type="submit" className="rounded-md bg-slate-900 px-4 py-1.5 text-xs font-semibold text-white hover:bg-slate-800">Send Invitation</button>
        </form>
      </section>

      {workerHealth && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">PostgreSQL OCR Worker &amp; Queue Health</h2>
          <pre className="mt-2 whitespace-pre-wrap rounded-lg bg-slate-50 p-3 text-xs text-slate-700">
            {JSON.stringify(workerHealth, null, 2)}
          </pre>
        </section>
      )}

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">Verification Provider Health</h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {Object.entries(providers).map(([name, info]) => (
            <div key={name} className="rounded-lg border border-slate-200 p-3 text-xs">
              <div className="font-semibold text-slate-900">{name}</div>
              <pre className="mt-1 whitespace-pre-wrap text-slate-600">{JSON.stringify(info, null, 2)}</pre>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
