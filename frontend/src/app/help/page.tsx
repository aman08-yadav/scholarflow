import Link from "next/link";
import { ArrowLeft } from "lucide-react";

export default function HelpPage() {
  return (
    <main className="mx-auto max-w-3xl space-y-6 px-4 py-8 text-sm text-slate-800">
      <Link href="/" className="inline-flex items-center gap-1.5 text-blue-700 hover:underline">
        <ArrowLeft className="h-4 w-4" /> Back to Home
      </Link>
      <h1 className="text-2xl font-bold text-slate-900">Help, First-Run Guide & FAQ</h1>
      <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-6">
        <div>
          <h2 className="font-semibold text-slate-900">How to Use ScholarFlow (New Applicant Guide)</h2>
          <ol className="mt-2 list-decimal pl-5 space-y-1 text-slate-700">
            <li>Sign up with your email (or click <strong>Try Demo Mode</strong> for an isolated synthetic sandbox).</li>
            <li>Create a scholarship application in the <strong>Applicant Portal</strong>.</li>
            <li>Upload your <strong>Marksheet</strong>, <strong>Identity Document (Aadhaar/PAN)</strong>, and <strong>Income Certificate</strong> (PDF, JPG, PNG, WEBP; max 5 MB, max 10 PDF pages, up to 15 uploads/day).</li>
            <li>Wait a few seconds for OCR (`QUEUED → PROCESSING → DONE`), inspect extracted fields & confidence, and correct any OCR errors side-by-side.</li>
            <li>Run <strong>Consistency Checks</strong> and <strong>Evaluate Eligibility</strong> to view the rule-by-rule explanation and download a PDF report.</li>
          </ol>
        </div>
        <div>
          <h2 className="font-semibold text-slate-900">Why does it sometimes take 30 seconds to load?</h2>
          <p className="mt-1 text-slate-700">
            ScholarFlow runs on ₹0 free-tier cloud hosting. After inactivity, the backend sleeps and wakes up automatically on the first request.
          </p>
        </div>
        <div className="pt-2">
          <Link href="/contact" className="font-medium text-blue-700 hover:underline">Need help? Contact / Send Feedback →</Link>
        </div>
      </section>
    </main>
  );
}
