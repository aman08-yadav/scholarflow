"use client";

import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";

const API_BASE =
  process.env.NEXT_PUBLIC_FORCE_DIRECT_API === "true"
    ? (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "")
    : "";

export function ServerWakeBanner() {
  const [waking, setWaking] = useState(false);

  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;

    async function ping() {
      try {
        const ctrl = new AbortController();
        const t = setTimeout(() => ctrl.abort(), 4500);
        const res = await fetch(`${API_BASE}/api/v1/health`, { signal: ctrl.signal });
        clearTimeout(t);
        if (!res.ok) throw new Error("not ok");
        if (active) setWaking(false);
      } catch {
        if (active) {
          setWaking(true);
          timer = setTimeout(ping, 4000);
        }
      }
    }

    ping();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, []);

  if (!waking) return null;

  return (
    <div
      role="status"
      aria-live="polite"
      className="flex items-center gap-2.5 rounded-lg border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-900"
    >
      <Loader2 className="h-4 w-4 animate-spin shrink-0" aria-hidden="true" />
      <span>
        Backend server is waking up from free-tier sleep (cold start can take 20–45 seconds). Retrying automatically...
      </span>
    </div>
  );
}
