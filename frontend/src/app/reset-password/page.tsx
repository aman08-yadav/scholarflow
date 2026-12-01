"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { TurnstileWidget } from "@/components/TurnstileWidget";
import { apiFetch } from "@/lib/api";

function ResetPasswordInner() {
  const params = useSearchParams();
  const [token, setToken] = useState(params.get("token") || "");
  const [newPassword, setNewPassword] = useState("");
  const [turnstileToken, setTurnstileToken] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    try {
      await apiFetch("/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ token, new_password: newPassword, turnstile_token: turnstileToken }),
      });
      setMsg("Password reset successful. You can now sign in.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Reset failed");
    }
  }

  return (
    <main className="mx-auto max-w-md space-y-6 px-4 py-12">
      <h1 className="text-xl font-bold text-slate-900">Reset Password</h1>
      <form onSubmit={handleSubmit} className="space-y-4 rounded-xl border border-slate-200 bg-white p-6">
        <div>
          <label className="block text-sm font-medium text-slate-700">Reset Token</label>
          <input type="text" required value={token} onChange={(e) => setToken(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-3 py-2 text-sm" />
        </div>
        <div>
          <label className="block text-sm font-medium text-slate-700">New Password (8+ chars, upper, lower, number)</label>
          <input type="password" required value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-3 py-2 text-sm" />
        </div>
        <TurnstileWidget onVerify={setTurnstileToken} />
        {err && <p className="rounded bg-red-50 p-2.5 text-sm text-red-700">{err}</p>}
        {msg && <p className="rounded bg-emerald-50 p-2.5 text-sm text-emerald-700">{msg}</p>}
        <button type="submit" className="w-full rounded bg-blue-700 py-2 text-sm font-semibold text-white hover:bg-blue-800">Reset Password</button>
      </form>
      <Link href="/" className="block text-sm text-blue-700 hover:underline">← Back to Sign In</Link>
    </main>
  );
}

export default function ResetPasswordPage() {
  return <Suspense fallback={<div className="p-8 text-sm">Loading...</div>}><ResetPasswordInner /></Suspense>;
}
