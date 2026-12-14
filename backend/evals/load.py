"""NFR-7 load check: fixed request rate against non-LLM endpoints, stdlib only.

    uv run python -m evals.load [--base http://localhost:8010] [--rps 20] [--seconds 30]

Paces requests at --rps across a thread pool and reports p50/p95/max latency and errors per path.
"""

import argparse
import json
import statistics
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

PATHS = ["/healthz", "/v1/runs?limit=20", "/v1/approvals", "/v1/audit?limit=50"]


def token(base: str) -> str:
    req = urllib.request.Request(
        f"{base}/v1/dev/token",
        data=json.dumps({"sub": "loadtest", "roles": ["approver"]}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        return str(json.load(r)["token"])


def hit(base: str, path: str, auth: str) -> tuple[str, float, bool]:
    headers = {"Authorization": f"Bearer {auth}"}
    req = urllib.request.Request(f"{base}{path}", headers=headers)
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            r.read()
            ok = r.status == 200
    except Exception:
        ok = False
    return path, (time.perf_counter() - start) * 1000, ok


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8010")
    ap.add_argument("--rps", type=int, default=20)
    ap.add_argument("--seconds", type=int, default=30)
    args = ap.parse_args()
    if not args.base.startswith(("http://", "https://")):
        raise SystemExit("--base must be an http(s) URL")
    auth = token(args.base)
    total = args.rps * args.seconds
    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=16) as pool:
        futures = []
        for i in range(total):
            time.sleep(max(0.0, start + i / args.rps - time.monotonic()))
            futures.append(pool.submit(hit, args.base, PATHS[i % len(PATHS)], auth))
        results = [f.result() for f in futures]
    elapsed = time.monotonic() - start
    print(f"{total} requests in {elapsed:.1f}s ({total / elapsed:.1f} rps achieved)")
    print("| Path | n | p50 ms | p95 ms | max ms | errors |\n|---|---|---|---|---|---|")
    for path in PATHS:
        ms = [m for p, m, _ in results if p == path]
        errors = sum(1 for p, _, ok in results if p == path and not ok)
        p95 = statistics.quantiles(ms, n=100)[94]
        print(
            f"| {path} | {len(ms)} | {statistics.median(ms):.1f} | {p95:.1f} | "
            f"{max(ms):.1f} | {errors} |"
        )


if __name__ == "__main__":
    main()
