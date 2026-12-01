"use client";

import { AlertTriangle } from "lucide-react";

interface DisclaimerBannerProps {
  title?: string;
  body?: string;
}

export function DisclaimerBanner({
  title = "Authenticity & Human-in-the-Loop Notice",
  body = "OCR extraction and consistency checks do NOT prove document authenticity. Only verification against an authorised issuing source yields SOURCE_VERIFIED. Automated eligibility outputs are advisory only; a human reviewer makes the final decision.",
}: DisclaimerBannerProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-amber-950 shadow-sm"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" aria-hidden="true" />
        <div className="text-sm leading-relaxed">
          <p className="font-semibold">{title}</p>
          <p className="mt-1 text-amber-900">{body}</p>
        </div>
      </div>
    </div>
  );
}
