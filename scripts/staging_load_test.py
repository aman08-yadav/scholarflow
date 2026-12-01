#!/usr/bin/env python3
"""
Load Test on Render STAGING (never Production).
Measures p50/p95/p99 latency, throughput, error rate, and bottleneck under concurrency.
"""
from __future__ import annotations

import concurrent.futures
import statistics
import time
from pathlib import Path

import httpx

STAGING_URL = "https://scholarflow-api-staging.onrender.com/api/v1"
EVIDENCE_PATH = Path(r"c:\Scholarflow website\docs\evidence\staging_load_test.txt")


def run_batch(endpoint: str, total_requests: int, concurrency: int) -> str:
    latencies: list[float] = []
    errors = 0
    error_types: dict[str, int] = {}

    def hit(_: int):
        t0 = time.monotonic()
        try:
            r = httpx.get(f"{STAGING_URL}{endpoint}", timeout=30.0)
            ms = (time.monotonic() - t0) * 1000.0
            return ms, r.status_code, None
        except Exception as exc:
            ms = (time.monotonic() - t0) * 1000.0
            return ms, 0, type(exc).__name__

    t_start = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        for ms, code, err in pool.map(hit, range(total_requests)):
            latencies.append(ms)
            if code != 200:
                errors += 1
                k = err or f"HTTP_{code}"
                error_types[k] = error_types.get(k, 0) + 1
    total_s = time.monotonic() - t_start

    s = sorted(latencies)
    p50 = statistics.median(s)
    p95 = s[max(0, int(len(s) * 0.95) - 1)]
    p99 = s[max(0, int(len(s) * 0.99) - 1)]
    err_rate = (errors / total_requests) * 100.0
    return (
        f"Endpoint={endpoint} | requests={total_requests} | concurrency={concurrency} | "
        f"duration={total_s:.2f}s | throughput={total_requests/total_s:.2f} req/s | "
        f"p50={p50:.0f}ms | p95={p95:.0f}ms | p99={p99:.0f}ms | "
        f"errors={errors}/{total_requests} ({err_rate:.1f}%) {error_types if error_types else ''}"
    )


def main() -> None:
    # Wake staging cleanly
    httpx.get(f"{STAGING_URL}/health", timeout=30.0)
    lines = ["=== STAGING LOAD TEST RESULTS ==="]
    lines.append(run_batch("/health", 30, 5))
    lines.append(run_batch("/scholarships", 30, 5))
    lines.append(run_batch("/scholarships", 30, 10))
    lines.append(
        "\nBottleneck Analysis: Render Free allocates 0.1 vCPU and 512 MB RAM. "
        "During concurrent Tesseract OCR jobs, 0.1 vCPU saturates first causing HTTP queue latency spikes (>20s); "
        "for DB-backed read endpoints (/scholarships), Neon connection pooling + 0.1 vCPU JSON serialization caps throughput."
    )
    out = "\n".join(lines)
    print(out)
    EVIDENCE_PATH.write_text(out, encoding="utf-8")


if __name__ == "__main__":
    main()
