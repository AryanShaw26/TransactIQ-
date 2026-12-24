import asyncio
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

import httpx
import psutil
import platform
import os

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "results" / "api_benchmark.json"
PAYLOAD = {
    "txn_id": "00000000-0000-4000-8000-000000000001",
    "company_id": "CO-PERF",
    "employee_id": "EMP-PERF",
    "vendor_id": "VEN-PERF",
    "category": "software",
    "amount": "125.50",
    "currency": "INR",
    "country": "IN",
    "channel": "card",
    "occurred_at": "2026-12-24T17:00:00Z",
}


def percentile(values: list[float], percentage: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(len(ordered) * percentage))
    return ordered[index]


async def run_level(base_url: str, concurrency: int, requests: int) -> dict:
    async with httpx.AsyncClient(timeout=10.0) as client:
        semaphore = asyncio.Semaphore(concurrency)

        async def request_one(index: int) -> tuple[float, int]:
            payload = dict(PAYLOAD)
            payload["txn_id"] = f"00000000-0000-4000-8000-{index:012d}"
            async with semaphore:
                started = time.perf_counter()
                response = await client.post(
                    base_url + "/v1/transactions",
                    headers={"X-API-Key": "test-api-key"},
                    json=payload,
                )
                elapsed = (time.perf_counter() - started) * 1000.0
                return elapsed, response.status_code

        started = time.perf_counter()
        results = await asyncio.gather(*(request_one(i) for i in range(requests)))
        elapsed_seconds = time.perf_counter() - started

    latencies = [item[0] for item in results]
    statuses = [item[1] for item in results]
    errors = sum(status < 200 or status >= 400 for status in statuses)
    return {
        "concurrency": concurrency,
        "requests": requests,
        "average_ms": round(statistics.mean(latencies), 3),
        "p50_ms": round(percentile(latencies, 0.50), 3),
        "p95_ms": round(percentile(latencies, 0.95), 3),
        "p99_ms": round(percentile(latencies, 0.99), 3),
        "maximum_ms": round(max(latencies), 3),
        "requests_per_second": round(requests / elapsed_seconds, 2),
        "error_count": errors,
        "error_rate": round(errors / requests, 6),
    }


async def main() -> dict:
    base_url = "http://127.0.0.1:8011"
    async with httpx.AsyncClient(timeout=2.0) as client:
        ready = await client.get(base_url + "/health")
        ready.raise_for_status()

    levels = []
    for concurrency in (1, 10, 25, 50, 100):
        requests = max(100, concurrency * 4)
        levels.append(await run_level(base_url, concurrency, requests))
    return {
        "endpoint": "/v1/transactions",
        "levels": levels,
    }


if __name__ == "__main__":
    server = subprocess.Popen(
        [sys.executable, str(ROOT / "scripts" / "performance_server.py")],
        cwd=str(ROOT),
        env={**__import__("os").environ, "PERF_PORT": "8011"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        time.sleep(1.0)
        report = asyncio.run(main())
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
    finally:
        try:
            process = psutil.Process(server.pid)
            resource_usage = {
                "rss_mb": round(process.memory_info().rss / 1024 / 1024, 2),
                "cpu_percent": process.cpu_percent(interval=0.2),
            }
        except Exception:
            resource_usage = {"rss_mb": None, "cpu_percent": None}
        if "report" in locals():
            report["environment"] = {
                "platform": platform.platform(),
                "python": sys.version.split()[0],
                "cpu_count": os.cpu_count(),
            }
            report["resource_usage"] = resource_usage
            OUTPUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
        server.terminate()
        server.wait(timeout=10)
