"""Small load test for a running NEXUS API (no extra dependencies beyond httpx).

    cd apps/api && uv run python ../../scripts/loadtest.py --base http://localhost:8000 --users 5 --concurrency 20 --seconds 30

Each virtual user signs up once, then loops over the read paths a person hits most
(dashboard, missions, approvals, knowledge search, notifications, me). Reports throughput,
latency percentiles and errors per endpoint. Use a test database: it creates accounts.
"""

from __future__ import annotations

import argparse
import asyncio
import random
import statistics
import time
import uuid
from collections import defaultdict

import httpx

PATHS = ["/dashboard", "/missions", "/approvals", "/knowledge/search?q=market", "/notifications", "/auth/me"]


async def signup(c: httpx.AsyncClient) -> dict:
    email = f"load-{uuid.uuid4().hex[:10]}@example.com"
    r = await c.post("/api/v1/auth/register", json={"email": email, "password": "load-test-password-1", "workspace_name": "Load"})
    r.raise_for_status()
    d = r.json()
    return {"Authorization": f"Bearer {d['token']}", "X-Workspace-Id": d["workspace_id"]}


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--users", type=int, default=5)
    ap.add_argument("--concurrency", type=int, default=20)
    ap.add_argument("--seconds", type=float, default=30)
    a = ap.parse_args()

    lat: dict[str, list[float]] = defaultdict(list)
    errors: dict[str, int] = defaultdict(int)
    limits = httpx.Limits(max_connections=a.concurrency, max_keepalive_connections=a.concurrency)
    async with httpx.AsyncClient(base_url=a.base, timeout=30, limits=limits) as c:
        users = [await signup(c) for _ in range(a.users)]
        stop = time.perf_counter() + a.seconds

        async def worker(i: int) -> None:
            h = users[i % len(users)]
            while time.perf_counter() < stop:
                path = random.choice(PATHS)
                t = time.perf_counter()
                try:
                    r = await c.get("/api/v1" + path, headers=h)
                    ok = r.status_code < 400
                except httpx.HTTPError:
                    ok = False
                lat[path].append((time.perf_counter() - t) * 1000)
                if not ok:
                    errors[path] += 1

        t0 = time.perf_counter()
        await asyncio.gather(*(worker(i) for i in range(a.concurrency)))
        elapsed = time.perf_counter() - t0

    def pct(xs: list[float], p: float) -> float:
        xs = sorted(xs)
        return xs[min(len(xs) - 1, int(p / 100 * len(xs)))]

    total = sum(len(v) for v in lat.values())
    every = [x for v in lat.values() for x in v]
    print(f"\n{total} requests in {elapsed:.1f}s → {total / elapsed:.0f} req/s · concurrency {a.concurrency} · errors {sum(errors.values())}")
    print(f"all       p50 {statistics.median(every):6.1f} ms   p95 {pct(every, 95):6.1f} ms   p99 {pct(every, 99):6.1f} ms")
    for path, xs in sorted(lat.items()):
        print(f"{path:28} n={len(xs):5}  p50 {statistics.median(xs):6.1f}  p95 {pct(xs, 95):6.1f}  err {errors[path]}")


if __name__ == "__main__":
    asyncio.run(main())
