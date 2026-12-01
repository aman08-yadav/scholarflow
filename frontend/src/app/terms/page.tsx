import Link from "next/link";
import { ArrowLeft } from "lucide-react";

export default function TermsPage() {
  return (
    <main className="mx-auto max-w-3xl space-y-6 px-4 py-8 text-sm text-slate-800">
      <Link href="/" className="inline-flex items-center gap-1.5 text-blue-700 hover:underline">
        <ArrowLeft className="h-4 w-4" /> Back to Home
      </Link>
      <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-amber-950">
        <strong>DRAFT TERMS OF USE (Pending Legal Review):</strong> ScholarFlow is an open prototype running on free-tier infrastructure with no SLA.
      </div>
      <h1 className="text-2xl font-bold text-slate-900">Terms of Use & Authenticity Disclaimer (Draft)</h1>
      <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-6 text-slate-700">
        <p><strong>What ScholarFlow Does:</strong> Extracts text via OCR, checks cross-document consistency, evaluates configurable scholarship rules, and produces explainable advisory recommendations.</p>
        <p><strong>What ScholarFlow Does NOT Do:</strong></p>
        <ul className="list-disc pl-5 space-y-1">
          <li>OCR and consistency checks are <strong>NOT</strong> proof of document authenticity.</li>
          <li>Automated outputs (<code>LIKELY_ELIGIBLE</code>, <code>LIKELY_INELIGIBLE</code>, <code>NEEDS_REVIEW</code>) are advisory only and never represent an official scholarship grant or rejection.</li>
          <li>Authorised-source verification uses a simulated provider (<code>SIMULATED – not a real verification</code>) unless government DigiLocker/board onboarding credentials are configured.</li>
        </ul>
      </section>
    </main>
  );
}
