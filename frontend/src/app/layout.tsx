import type { Metadata } from "next";
import "./globals.css";
import { SiteFooter } from "@/components/SiteFooter";
import { ServerWakeBanner } from "@/components/ServerWakeBanner";

export const metadata: Metadata = {
  title: "ScholarFlow — Document Verification & Explainable Scholarship Eligibility",
  description:
    "OCR-based document verification and explainable scholarship eligibility platform with DPDP Act 2023 privacy by design.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="flex min-h-screen flex-col bg-slate-50 text-slate-900 antialiased">
        <div className="mx-auto w-full max-w-6xl px-4 pt-3">
          <ServerWakeBanner />
        </div>
        <div className="flex-1">{children}</div>
        <SiteFooter />
      </body>
    </html>
  );
}
