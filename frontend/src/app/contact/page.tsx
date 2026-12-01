"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowLeft, Send } from "lucide-react";
import { apiFetch } from "@/lib/api";

export default function ContactPage() {
  const [email, setEmail] = useState("");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setStatus(null);
    try {
      const res = await apiFetch<{ message: string }>("/support/feedback", {
        method: "POST",
        body: JSON.stringify({ email, subject, message }),
      });
      setStatus(res.message);
      setSubject("");
      setMessage("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send message");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto max-w-2xl space-y-6 px-4 py-8">
      <Link href="/" className="inline-flex items-center gap-1.5 text-sm text-blue-700 hover:underline">
        <ArrowLeft className="h-4 w-4" /> Back to Home
      </Link>
      <h1 className="text-2xl font-bold text-slate-900">Contact & Feedback</h1>
      <form onSubmit={handleSubmit} className="space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div>
          <label htmlFor="fb-email" className="block text-sm font-medium text-slate-700">Your Email</label>
          <input id="fb-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm" />
        </div>
        <div>
          <label htmlFor="fb-subj" className="block text-sm font-medium text-slate-700">Subject</label>
          <input id="fb-subj" type="text" required minLength={3} value={subject} onChange={(e) => setSubject(e.target.value)} className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm" />
        </div>
        <div>
          <label htmlFor="fb-msg" className="block text-sm font-medium text-slate-700">Message</label>
          <textarea id="fb-msg" rows={4} required minLength={10} value={message} onChange={(e) => setMessage(e.target.value)} className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm" />
        </div>
        {error && <p className="rounded bg-red-50 p-2.5 text-sm text-red-700">{error}</p>}
        {status && <p className="rounded bg-emerald-50 p-2.5 text-sm text-emerald-700">{status}</p>}
        <button type="submit" disabled={busy} className="inline-flex items-center gap-2 rounded-md bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800 disabled:opacity-50">
          <Send className="h-4 w-4" /> {busy ? "Sending..." : "Send Feedback"}
        </button>
      </form>
    </main>
  );
}
