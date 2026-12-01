"use client";

import { AlertCircle, CheckCircle2, Clock, HelpCircle, ShieldAlert, ShieldCheck, XCircle } from "lucide-react";

const STATUS_CONFIG: Record<string, { bg: string; text: string; border: string; Icon: typeof CheckCircle2 }> = {
  SOURCE_VERIFIED: { bg: "bg-emerald-50", text: "text-emerald-800", border: "border-emerald-300", Icon: ShieldCheck },
  LIKELY_ELIGIBLE: { bg: "bg-emerald-50", text: "text-emerald-800", border: "border-emerald-300", Icon: CheckCircle2 },
  APPROVED: { bg: "bg-emerald-50", text: "text-emerald-800", border: "border-emerald-300", Icon: CheckCircle2 },
  PASS: { bg: "bg-emerald-50", text: "text-emerald-800", border: "border-emerald-300", Icon: CheckCircle2 },
  CONSISTENT: { bg: "bg-blue-50", text: "text-blue-800", border: "border-blue-300", Icon: CheckCircle2 },
  EXTRACTED: { bg: "bg-sky-50", text: "text-sky-800", border: "border-sky-300", Icon: Clock },
  CLASSIFIED: { bg: "bg-indigo-50", text: "text-indigo-800", border: "border-indigo-300", Icon: Clock },
  SOURCE_MISMATCH: { bg: "bg-red-50", text: "text-red-800", border: "border-red-300", Icon: ShieldAlert },
  INCONSISTENT: { bg: "bg-red-50", text: "text-red-800", border: "border-red-300", Icon: XCircle },
  LIKELY_INELIGIBLE: { bg: "bg-red-50", text: "text-red-800", border: "border-red-300", Icon: XCircle },
  REJECTED: { bg: "bg-red-50", text: "text-red-800", border: "border-red-300", Icon: XCircle },
  FAIL: { bg: "bg-red-50", text: "text-red-800", border: "border-red-300", Icon: XCircle },
  SOURCE_UNAVAILABLE: { bg: "bg-amber-50", text: "text-amber-900", border: "border-amber-300", Icon: AlertCircle },
  NEEDS_HUMAN_REVIEW: { bg: "bg-amber-50", text: "text-amber-900", border: "border-amber-300", Icon: HelpCircle },
  NEEDS_REVIEW: { bg: "bg-amber-50", text: "text-amber-900", border: "border-amber-300", Icon: HelpCircle },
  UNKNOWN: { bg: "bg-slate-100", text: "text-slate-700", border: "border-slate-300", Icon: HelpCircle },
};

export function StatusChip({ status }: { status: string }) {
  const cfg = STATUS_CONFIG[status] || {
    bg: "bg-slate-100",
    text: "text-slate-800",
    border: "border-slate-300",
    Icon: Clock,
  };
  const Icon = cfg.Icon;

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${cfg.bg} ${cfg.text} ${cfg.border}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{status.replace(/_/g, " ")}</span>
    </span>
  );
}
