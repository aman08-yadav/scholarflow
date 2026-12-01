import Link from "next/link";

export function SiteFooter() {
  return (
    <footer className="mt-12 border-t border-slate-200 bg-white py-6 text-xs text-slate-600">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4">
        <p>
          ScholarFlow (Prototype — Rs 0 Free-Tier Build). Draft legal policies pending legal review.
        </p>
        <nav aria-label="Footer navigation" className="flex flex-wrap gap-4 font-medium text-slate-700">
          <Link href="/help" className="hover:text-blue-700 hover:underline">Help & FAQ</Link>
          <Link href="/privacy" className="hover:text-blue-700 hover:underline">Privacy (Draft)</Link>
          <Link href="/terms" className="hover:text-blue-700 hover:underline">Terms (Draft)</Link>
          <Link href="/contact" className="hover:text-blue-700 hover:underline">Contact</Link>
          <Link href="/status" className="hover:text-blue-700 hover:underline">System Status</Link>
        </nav>
      </div>
    </footer>
  );
}
