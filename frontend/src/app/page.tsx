"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { FileCheck2, ShieldCheck, Users, ClipboardList, Globe, LogIn, Sparkles, Info, LogOut } from "lucide-react";
import { DisclaimerBanner } from "@/components/DisclaimerBanner";
import { TurnstileWidget } from "@/components/TurnstileWidget";
import { apiFetch, AuthTokens } from "@/lib/api";
import { Locale, TRANSLATIONS } from "@/lib/i18n";

interface MeUser {
  id: string;
  email: string;
  full_name: string;
  role: "APPLICANT" | "REVIEWER" | "ADMIN" | "AUDITOR";
}

function rolePortalPath(role?: string): string {
  if (role === "REVIEWER") return "/reviewer";
  if (role === "ADMIN") return "/admin";
  if (role === "AUDITOR") return "/audit";
  return "/applicant";
}

export default function HomePage() {
  const router = useRouter();
  const [locale, setLocale] = useState<Locale>("en");
  const t = TRANSLATIONS[locale];

  const [mode, setMode] = useState<"login" | "register" | "forgot">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [consent, setConsent] = useState(false);
  const [turnstileToken, setTurnstileToken] = useState("");
  const [turnstileReset, setTurnstileReset] = useState(0);
  const [currentUser, setCurrentUser] = useState<MeUser | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleTurnstile = useCallback((tok: string) => setTurnstileToken(tok), []);

  useEffect(() => {
    const saved = localStorage.getItem("sf_token");
    if (!saved) return;
    apiFetch<MeUser>("/auth/me", {}, saved)
      .then(setCurrentUser)
      .catch(() => localStorage.removeItem("sf_token"));
  }, []);

  function switchMode(nextMode: "login" | "register" | "forgot") {
    setMode(nextMode);
    setError(null);
    setMessage(null);
    setTurnstileReset((n) => n + 1);
  }

  function handleSignOut() {
    localStorage.removeItem("sf_token");
    setCurrentUser(null);
    setMessage("Signed out.");
    setError(null);
  }

  async function handleAuth(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setLoading(true);
    try {
      if (mode === "login") {
        const tokens = await apiFetch<AuthTokens>("/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password, turnstile_token: turnstileToken }),
        });
        localStorage.setItem("sf_token", tokens.access_token);
        const me = await apiFetch<MeUser>("/auth/me", {}, tokens.access_token).catch(() => null);
        if (me) setCurrentUser(me);
        setMessage("Signed in! Redirecting to your portal...");
        setTimeout(() => router.push(rolePortalPath(me?.role)), 500);
      } else if (mode === "register") {
        await apiFetch("/auth/register", {
          method: "POST",
          body: JSON.stringify({
            email,
            password,
            full_name: fullName,
            consent_accepted: consent,
            turnstile_token: turnstileToken,
          }),
        });
        setMessage("Account created! Check your email to verify your address, then sign in.");
        setMode("login");
      } else {
        const res = await apiFetch<{ message: string }>("/auth/forgot-password", {
          method: "POST",
          body: JSON.stringify({ email, turnstile_token: turnstileToken }),
        });
        setMessage(res.message);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setTurnstileReset((n) => n + 1);
      setLoading(false);
    }
  }

  async function handleDemoMode() {
    setError(null);
    setMessage(null);
    setLoading(true);
    try {
      const tokens = await apiFetch<AuthTokens>("/auth/demo-session", { method: "POST" });
      localStorage.setItem("sf_token", tokens.access_token);
      setMessage("Isolated synthetic sandbox session started! Opening Applicant Portal...");
      setTimeout(() => router.push("/applicant"), 700);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start sandbox mode");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-4">
          <div className="flex items-center gap-2.5">
            <ShieldCheck className="h-7 w-7 text-blue-700 shrink-0" aria-hidden="true" />
            <div>
              <h1 className="text-lg font-bold text-slate-900">{t.appTitle}</h1>
              <p className="text-xs text-slate-600">{t.tagline}</p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <Link href="/status" className="text-xs font-medium text-slate-600 hover:text-blue-700 hover:underline">
              Status
            </Link>
            <Link href="/help" className="text-xs font-medium text-slate-600 hover:text-blue-700 hover:underline">
              Help
            </Link>
            <div className="flex items-center gap-1.5">
              <Globe className="h-4 w-4 text-slate-500" aria-hidden="true" />
              <label htmlFor="lang-select" className="sr-only">Language</label>
              <select
                id="lang-select"
                value={locale}
                onChange={(e) => setLocale(e.target.value as Locale)}
                className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-sm text-slate-700"
              >
                <option value="en">English</option>
                <option value="hi">हिन्दी (Hindi)</option>
                <option value="pa">ਪੰਜਾਬੀ (Punjabi)</option>
              </select>
            </div>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-4 py-6">
        <DisclaimerBanner title={t.disclaimerTitle} body={t.disclaimerBody} />

        {/* Prototype Warning & First-Run Guide */}
        <div className="flex items-start gap-3 rounded-lg border border-slate-200 bg-white p-4 text-xs text-slate-700">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-blue-700" aria-hidden="true" />
          <div>
            <strong>Prototype Notice & Quick Guide:</strong> This is a free-tier prototype project (auto-deletes uploads after 30 days). Only upload documents you are comfortable sharing. Accepted formats: <strong>PDF, JPG, PNG, WEBP</strong> (max 5 MB, 10 pages).{" "}
            <Link href="/help" className="font-semibold text-blue-700 hover:underline">Read First-Run Guide →</Link>
          </div>
        </div>

        <div className="grid gap-8 md:grid-cols-2">
          {/* Auth Card */}
          <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            {currentUser && (
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-blue-200 bg-blue-50 p-3 text-xs text-blue-900">
                <div>
                  Signed in as <strong>{currentUser.full_name}</strong> ({currentUser.role})
                </div>
                <div className="flex items-center gap-2">
                  <Link href={rolePortalPath(currentUser.role)} className="rounded bg-blue-700 px-2.5 py-1 font-semibold text-white hover:bg-blue-800">
                    Open Portal →
                  </Link>
                  <button type="button" onClick={handleSignOut} className="inline-flex items-center gap-1 rounded border border-blue-300 bg-white px-2.5 py-1 font-medium text-blue-800 hover:bg-blue-100">
                    <LogOut className="h-3 w-3" /> Sign Out
                  </button>
                </div>
              </div>
            )}

            <div className="mb-4 flex flex-wrap gap-2 border-b border-slate-200 pb-3">
              <button
                type="button"
                onClick={() => switchMode("login")}
                className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                  mode === "login" ? "bg-blue-700 text-white" : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                {t.login}
              </button>
              <button
                type="button"
                onClick={() => switchMode("register")}
                className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                  mode === "register" ? "bg-blue-700 text-white" : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                {t.register}
              </button>
              <button
                type="button"
                onClick={() => switchMode("forgot")}
                className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                  mode === "forgot" ? "bg-blue-700 text-white" : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                Forgot Password
              </button>
            </div>

            <form onSubmit={handleAuth} className="space-y-4">
              {mode === "register" && (
                <div>
                  <label htmlFor="auth-name" className="block text-sm font-medium text-slate-700">Full Name</label>
                  <input
                    id="auth-name"
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              )}

              <div>
                <label htmlFor="auth-email" className="block text-sm font-medium text-slate-700">Email</label>
                <input
                  id="auth-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                />
              </div>

              {mode !== "forgot" && (
                <div>
                  <label htmlFor="auth-pw" className="block text-sm font-medium text-slate-700">
                    Password {mode === "register" && <span className="text-xs font-normal text-slate-500">(8+ chars, upper, lower, number)</span>}
                  </label>
                  <input
                    id="auth-pw"
                    type="password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              )}

              {mode === "register" && (
                <label className="flex items-start gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    required
                    checked={consent}
                    onChange={(e) => setConsent(e.target.checked)}
                    className="mt-0.5"
                  />
                  <span>
                    I grant explicit consent under our{" "}
                    <Link href="/privacy" className="text-blue-700 underline">Privacy Policy (Draft)</Link>{" "}
                    for OCR processing &amp; eligibility assessment.
                  </span>
                </label>
              )}

              <TurnstileWidget onVerify={handleTurnstile} resetSignal={turnstileReset} />

              {error && <p role="alert" className="rounded-md bg-red-50 p-2.5 text-sm text-red-700">{error}</p>}
              {message && <p role="status" className="rounded-md bg-emerald-50 p-2.5 text-sm text-emerald-700">{message}</p>}

              <button
                type="submit"
                disabled={loading}
                className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800 disabled:opacity-50"
              >
                <LogIn className="h-4 w-4" aria-hidden="true" />
                {loading ? "Processing..." : mode === "login" ? t.login : mode === "register" ? t.register : "Send Reset Email"}
              </button>
            </form>

            <div className="mt-4 border-t border-slate-100 pt-4">
              <button
                type="button"
                onClick={handleDemoMode}
                disabled={loading}
                className="inline-flex w-full items-center justify-center gap-2 rounded-md border border-slate-300 bg-slate-50 px-4 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-100"
              >
                <Sparkles className="h-4 w-4 text-amber-600" aria-hidden="true" />
                Try Demo Mode (Isolated Synthetic Sandbox — No Account Needed)
              </button>
            </div>
          </section>

          {/* Portals Grid */}
          <section className="grid gap-4 sm:grid-cols-2">
            <Link
              href="/applicant"
              className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-blue-400"
            >
              <FileCheck2 className="h-7 w-7 text-blue-700" aria-hidden="true" />
              <div className="mt-4">
                <h2 className="font-semibold text-slate-900">{t.applicantPortal}</h2>
                <p className="mt-1 text-xs text-slate-600">
                  Upload marksheets, ID &amp; income certificates, inspect OCR bounding boxes, and evaluate eligibility.
                </p>
              </div>
            </Link>

            <Link
              href="/reviewer"
              className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-blue-400"
            >
              <Users className="h-7 w-7 text-indigo-700" aria-hidden="true" />
              <div className="mt-4">
                <h2 className="font-semibold text-slate-900">{t.reviewerWorkspace}</h2>
                <p className="mt-1 text-xs text-slate-600">
                  Staff only (invitation): review queued applications side-by-side with consistency checks &amp; decisions.
                </p>
              </div>
            </Link>

            <Link
              href="/admin"
              className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-blue-400"
            >
              <ClipboardList className="h-7 w-7 text-emerald-700" aria-hidden="true" />
              <div className="mt-4">
                <h2 className="font-semibold text-slate-900">{t.adminConsole}</h2>
                <p className="mt-1 text-xs text-slate-600">
                  Admin only: rule builder, staff invitations, analytics, provider health &amp; OCR queue metrics.
                </p>
              </div>
            </Link>

            <Link
              href="/audit"
              className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-blue-400"
            >
              <ShieldCheck className="h-7 w-7 text-amber-700" aria-hidden="true" />
              <div className="mt-4">
                <h2 className="font-semibold text-slate-900">{t.auditLog}</h2>
                <p className="mt-1 text-xs text-slate-600">
                  Auditor only: verify SHA-256 hash-chained audit logs and export compliance CSV.
                </p>
              </div>
            </Link>
          </section>
        </div>
      </main>
    </div>
  );
}
