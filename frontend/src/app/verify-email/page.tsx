"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { apiFetch } from "@/lib/api";

function VerifyEmailInner() {
  const params = useSearchParams();
  const [token, setToken] = useState(params.get("token") || "");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    const t = params.get("token");
    if (t) {
      setToken(t);
      apiFetch<{ verified: boolean; email: string }>("/auth/verify-email", {
        method: "POST",
        body: JSON.stringify({ token: t }),
      })
        .then((res) => setMsg(`Email ${res.email} verified! You can now sign in.`))
        .catch((e) => setErr(e.message));
    }
  }, [params]);

  async function submitManual(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    try {
      const res = await apiFetch<{ verified: boolean; email: string }>("/auth/verify-email", {
        method: "POST",
        body: JSON.stringify({ token }),
      });
      setMsg(`Email ${res.email} verified!`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Verification failed");
    }
  }

  return (
    <main className="mx-auto max-w-md space-y-6 px-4 py-12">
      <h1 className="text-xl font-bold text-slate-900">Verify Your Email</h1>
      {msg && <p className="rounded bg-emerald-50 p-3 text-sm text-emerald-800">{msg}</p>}
      {err && <p className="rounded bg-red-50 p-3 text-sm text-red-700">{err}</p>}
      <form onSubmit={submitManual} className="space-y-3 rounded-xl border border-slate-200 bg-white p-5">
        <label className="block text-sm font-medium text-slate-700">Verification Token</label>
        <input type="text" required value={token} onChange={(e) => setToken(e.target.value)} className="w-full rounded border border-slate-300 px-3 py-2 text-sm" />
        <button type="submit" className="w-full rounded bg-blue-700 py-2 text-sm font-semibold text-white hover:bg-blue-800">Verify Email</button>
      </form>
      <Link href="/" className="block text-sm text-blue-700 hover:underline">← Back to Sign In</Link>
    </main>
  );
}

export default function VerifyEmailPage() {
  return <Suspense fallback={<div className="p-8 text-sm">Loading...</div>}><VerifyEmailInner /></Suspense>;
}
