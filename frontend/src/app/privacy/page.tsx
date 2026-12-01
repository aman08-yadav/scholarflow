import Link from "next/link";
import { ArrowLeft } from "lucide-react";

export default function PrivacyPage() {
  return (
    <main className="mx-auto max-w-3xl space-y-6 px-4 py-8 text-sm text-slate-800">
      <Link href="/" className="inline-flex items-center gap-1.5 text-blue-700 hover:underline">
        <ArrowLeft className="h-4 w-4" /> Back to Home
      </Link>
      <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-amber-950">
        <strong>DRAFT POLICY (Pending Formal Legal Review):</strong> This is a prototype project. Only upload synthetic or sample documents you are comfortable sharing. Do not treat this page as formal legal certification.
      </div>
      <h1 className="text-2xl font-bold text-slate-900">Privacy & Data Retention Policy (Draft)</h1>
      <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-6">
        <h2 className="font-semibold text-slate-900">1. Alignment with DPDP Act Principles</h2>
        <ul className="list-disc pl-5 space-y-1.5 text-slate-700">
          <li><strong>Explicit Consent:</strong> Recorded with timestamp and policy version before document processing.</li>
          <li><strong>Purpose Limitation & Data Minimisation:</strong> Data is used solely for OCR extraction, consistency checking, and explainable scholarship eligibility assessment.</li>
          <li><strong>Aadhaar Handling:</strong> Full 12-digit Aadhaar numbers are never stored or displayed. Only masked last 4 digits (<code>XXXX-XXXX-1234</code>) and a salted HMAC-SHA256 hash are stored.</li>
          <li><strong>Access, Correction & Erasure:</strong> Applicants can export their data and trigger immediate file & application deletion from the Applicant Portal.</li>
        </ul>
        <h2 className="pt-3 font-semibold text-slate-900">2. Automatic Retention & Deletion</h2>
        <p className="text-slate-700">
          Uploaded documents are automatically deleted from private object storage and soft-deleted in the database after <strong>30 days</strong>. When you request deletion, your files and personal records are removed immediately; only minimal SHA-256 hash-chained audit entries (with PII scrubbed) are retained so tamper-evidence remains intact.
        </p>
      </section>
    </main>
  );
}
