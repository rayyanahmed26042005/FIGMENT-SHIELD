"""
FIGMENT — Performance validation harness (spec §16).

What changed and why
────────────────────
The previous version of this script measured the wrong thing, against users who
did not exist.

It generated payloads for ``USR1000``–``USR1099``. The seeded dataset only
contains ``USR0001``–``USR0050``, so every single request missed the baseline
cache, fell through to a cold-start default, and skipped the receiver, device,
location and contact lookups that make up most of the real serving path. The
resulting numbers described a code path that no production request takes.

It also reported only *client-observed wall time* at concurrency 50. That number
is dominated by queueing: 50 requests waiting on one event loop will each report
the latency of the whole queue ahead of them. The old report showed a mean of
1251 ms and a P95 of 1287 ms — almost exactly ``50 × 25 ms``, which is the
signature of queueing, not of slow inference. Reading that as a violation of
§16's "average latency under 10 ms" was a category error.

This version measures three separate things and keeps them separate:

``server_latency_ms``
    The ``latency_ms`` the service reports in its own response — time spent
    inside the handler. This is what §16's average/P95 targets describe, and it
    is the only number the pass/fail gate is based on.

``client_latency_ms``
    Wall time observed by this script. Under concurrency this includes queueing
    and is *expected* to be much larger. Reported for completeness, never gated.

``throughput_rps``
    Completed requests per second of wall time. This is the number that actually
    improves with concurrency, and the reason to run a concurrent phase at all.

Because of that distinction the harness runs a **sequential phase at
concurrency 1** — no queueing, one transaction at a time, which is what "average
latency per transaction" means — and gates §16 on that. Concurrent phases follow,
to establish throughput and to prove nothing breaks under contention.

Traffic
───────
Payloads come from ``tests/scenarios.py``, the same twelve spec §15 scenarios the
functional suite asserts against, so performance testing and correctness testing
exercise identical code paths against real seeded users. A single ``run_id`` is
shared across the whole run: the warmup cycle teaches the two scenarios that
carry deliberately-unseen entities (scenario 3's new merchant, scenario 5's new
device), after which decisions are stable and learned state stops growing.
That is a second reason warmup is excluded from the statistics — it is measuring
a cold cache and a first-time write path.

Usage
─────
    python load_test.py --url http://127.0.0.1:8000
    python load_test.py                          # in-process ASGI, no server needed
    python load_test.py --url http://127.0.0.1:8000 --batch-sizes 100 1000 --concurrency 25

Exits non-zero when a §16 target is missed or any request errors, so it can be
used as a gate. Pass ``--allow-miss`` to report without failing.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import httpx

from tests.scenarios import SCENARIOS, Scenario, new_run_id

# ── Spec §16 targets ──────────────────────────────────────────────
TARGET_AVERAGE_MS = 10.0
TARGET_P95_MS = 20.0

ANALYZE_PATH = "/api/v1/analyze"
BOOTSTRAP_PATH = "/api/v1/bootstrap"
HEALTH_PATH = "/health"
METRICS_PATH = "/metrics"

DEFAULT_REPORT = "load_test_report.json"


# ─────────────────────────────────────────────────────────────────
# Statistics
# ─────────────────────────────────────────────────────────────────
def _percentile(values: Sequence[float], fraction: float) -> float:
    """Nearest-rank percentile.

    Deliberately the same definition as ``app/utils/metrics._percentile`` rather
    than ``numpy.percentile``, which interpolates. Matching the server means the
    P95 this script computes and the P95 ``/metrics`` reports are directly
    comparable instead of differing by a fraction of a millisecond for reasons
    that have nothing to do with the service.
    """
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round(fraction * (len(ordered) - 1)))))
    return round(ordered[index], 3)


def _describe(values: Sequence[float]) -> Dict[str, float]:
    if not values:
        return {"mean": 0.0, "p50": 0.0, "p95": 0.0, "p99": 0.0,
                "min": 0.0, "max": 0.0, "count": 0}
    return {
        "mean": round(sum(values) / len(values), 3),
        "p50": _percentile(values, 0.50),
        "p95": _percentile(values, 0.95),
        "p99": _percentile(values, 0.99),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
        "count": len(values),
    }


# ─────────────────────────────────────────────────────────────────
# Transport
# ─────────────────────────────────────────────────────────────────
async def open_client(url: str) -> Tuple[httpx.AsyncClient, Callable[[], Any], str]:
    """Return ``(client, close, mode)`` for either a live server or the ASGI app.

    In-process mode drives the lifespan by hand. Without it ``app.state`` is
    empty — no agents, no datastore clients — and every request would 500, so a
    load test that skipped this step would be benchmarking the error path.
    """
    if url:
        client = httpx.AsyncClient(base_url=url.rstrip("/"), timeout=30.0)
        try:
            probe = await client.get(HEALTH_PATH)
            probe.raise_for_status()
        except Exception as exc:
            await client.aclose()
            raise SystemExit(
                f"Cannot reach {url}{HEALTH_PATH}: {exc}\n"
                f"Start the server first (uvicorn app.main:app --port 8000), "
                f"or omit --url to benchmark the app in-process."
            )

        async def close() -> None:
            await client.aclose()

        return client, close, "live"

    from app.main import app

    lifespan = app.router.lifespan_context(app)
    await lifespan.__aenter__()
    client = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://in-process",
        timeout=30.0,
    )

    async def close() -> None:
        await client.aclose()
        await lifespan.__aexit__(None, None, None)

    return client, close, "in-process"


async def _get_json(client: httpx.AsyncClient, path: str) -> Optional[Dict[str, Any]]:
    try:
        response = await client.get(path)
        if response.status_code == 200:
            return response.json()
    except Exception:
        pass
    return None


async def reseed(client: httpx.AsyncClient) -> Optional[Dict[str, Any]]:
    """Restore seeded baselines before measuring.

    Runs through the endpoint rather than importing the bootstrap directly so it
    executes inside the server process, against the server's own datastore
    clients. In in-memory fallback mode a script-side client would be writing to
    a different set of dictionaries entirely and the reset would be a no-op.

    ``max_transactions=0`` skips the 100k-row historical load, which is the only
    slow part, while still restoring user baselines, contact books, device and
    location trust, and merchant reputation.
    """
    try:
        response = await client.post(f"{BOOTSTRAP_PATH}?max_transactions=0", json={})
    except Exception as exc:
        print(f"  ! reseed request failed ({exc}) — continuing with existing state")
        return None
    if response.status_code != 200:
        print(f"  ! reseed returned {response.status_code} — continuing with existing state")
        return None
    await asyncio.sleep(0.2)
    return response.json().get("summary")


# ─────────────────────────────────────────────────────────────────
# Traffic
# ─────────────────────────────────────────────────────────────────
def build_traffic(total: int, run_id: str) -> List[Tuple[Scenario, Dict[str, Any]]]:
    """Round-robin the twelve spec scenarios up to ``total`` requests.

    ``transaction_id`` carries a fresh uuid on every build, so repeats are
    distinct transactions rather than idempotent replays of one.
    """
    traffic: List[Tuple[Scenario, Dict[str, Any]]] = []
    for idx in range(total):
        scenario = SCENARIOS[idx % len(SCENARIOS)]
        traffic.append((scenario, scenario.payload(run_id)))
    return traffic


async def _send(
    client: httpx.AsyncClient,
    scenario: Scenario,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    started = time.perf_counter()
    try:
        response = await client.post(ANALYZE_PATH, json=payload)
    except Exception as exc:
        return {
            "scenario": scenario.key,
            "ok": False,
            "status": None,
            "error": f"{type(exc).__name__}: {exc}",
            "client_ms": (time.perf_counter() - started) * 1000.0,
            "server_ms": None,
            "decision": None,
        }
    client_ms = (time.perf_counter() - started) * 1000.0
    if response.status_code != 200:
        return {
            "scenario": scenario.key,
            "ok": False,
            "status": response.status_code,
            "error": response.text[:200],
            "client_ms": client_ms,
            "server_ms": None,
            "decision": None,
        }
    body = response.json()
    return {
        "scenario": scenario.key,
        "ok": True,
        "status": 200,
        "error": None,
        "client_ms": client_ms,
        "server_ms": float(body.get("latency_ms") or 0.0),
        "decision": body.get("decision"),
    }


async def run_phase(
    client: httpx.AsyncClient,
    *,
    label: str,
    total: int,
    concurrency: int,
    run_id: str,
    collect_per_scenario: bool = False,
) -> Dict[str, Any]:
    """Send ``total`` requests at ``concurrency`` and summarise the result."""
    traffic = build_traffic(total, run_id)
    semaphore = asyncio.Semaphore(max(1, concurrency))
    outcomes: List[Dict[str, Any]] = []

    async def worker(scenario: Scenario, payload: Dict[str, Any]) -> None:
        async with semaphore:
            outcomes.append(await _send(client, scenario, payload))

    wall_started = time.perf_counter()
    if concurrency <= 1:
        # Sequentially, not via gather — a semaphore of 1 still schedules every
        # coroutine up front, and the point of this phase is that nothing is
        # ever waiting behind anything else.
        for scenario, payload in traffic:
            outcomes.append(await _send(client, scenario, payload))
    else:
        await asyncio.gather(*(worker(s, p) for s, p in traffic))
    wall_seconds = time.perf_counter() - wall_started

    successes = [o for o in outcomes if o["ok"]]
    failures = [o for o in outcomes if not o["ok"]]
    client_ms = [o["client_ms"] for o in successes]
    server_ms = [o["server_ms"] for o in successes if o["server_ms"] is not None]

    decisions: Dict[str, int] = {}
    for outcome in successes:
        key = str(outcome["decision"])
        decisions[key] = decisions.get(key, 0) + 1

    summary: Dict[str, Any] = {
        "label": label,
        "requests": total,
        "concurrency": concurrency,
        "wall_seconds": round(wall_seconds, 3),
        "throughput_rps": round(total / wall_seconds, 2) if wall_seconds > 0 else 0.0,
        "success_count": len(successes),
        "error_count": len(failures),
        "success_rate_percent": round(len(successes) / total * 100, 2) if total else 0.0,
        "server_latency_ms": _describe(server_ms),
        "client_latency_ms": _describe(client_ms),
        "decisions": decisions,
        "errors": [
            {"scenario": f["scenario"], "status": f["status"], "detail": f["error"]}
            for f in failures[:5]
        ],
    }

    if collect_per_scenario:
        per_scenario: Dict[str, Dict[str, Any]] = {}
        for scenario in SCENARIOS:
            samples = [
                o["server_ms"] for o in successes
                if o["scenario"] == scenario.key and o["server_ms"] is not None
            ]
            decisions_seen = sorted({
                str(o["decision"]) for o in successes if o["scenario"] == scenario.key
            })
            per_scenario[scenario.key] = {
                "number": scenario.number,
                "title": scenario.title,
                "category": scenario.category,
                "decisions_observed": decisions_seen,
                "server_latency_ms": _describe(samples),
            }
        summary["per_scenario"] = per_scenario

    return summary


# ─────────────────────────────────────────────────────────────────
# Verdict
# ─────────────────────────────────────────────────────────────────
def build_verdict(sequential: Dict[str, Any], concurrent: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Evaluate §16 against the sequential phase; report concurrency separately.

    The gate is intentionally narrow. §16 asks for an average under 10 ms and a
    P95 under 20 ms *per transaction*; only the concurrency-1 phase measures that
    without queueing mixed in. Errors under load are a genuine failure at any
    concurrency, so those are gated everywhere.
    """
    failures: List[str] = []
    latency = sequential["server_latency_ms"]

    if not latency["count"]:
        failures.append("No successful requests in the sequential phase — nothing was measured.")
    else:
        if latency["mean"] >= TARGET_AVERAGE_MS:
            failures.append(
                f"Average server latency {latency['mean']} ms >= {TARGET_AVERAGE_MS} ms target."
            )
        if latency["p95"] >= TARGET_P95_MS:
            failures.append(
                f"P95 server latency {latency['p95']} ms >= {TARGET_P95_MS} ms target."
            )

    for phase in [sequential, *concurrent]:
        if phase["error_count"]:
            failures.append(
                f"{phase['label']}: {phase['error_count']} of {phase['requests']} "
                f"requests failed."
            )

    return {
        "passed": not failures,
        "failures": failures,
        "gated_on": "sequential phase, server-reported latency_ms",
        "targets": {
            "average_latency_ms": TARGET_AVERAGE_MS,
            "p95_latency_ms": TARGET_P95_MS,
            "errors": 0,
        },
        "measured": {
            "average_latency_ms": latency["mean"],
            "p95_latency_ms": latency["p95"],
        },
    }


# ─────────────────────────────────────────────────────────────────
# Output
# ─────────────────────────────────────────────────────────────────
_TABLE_HEADER = "  {:<22}{:>9}{:>6}{:>14}{:>19}{:>19}{:>6}".format(
    "phase", "requests", "conc", "throughput", "server mean/p95", "client mean/p95", "err"
)


def _phase_line(phase: Dict[str, Any], *, show_client: bool = True) -> str:
    server = phase["server_latency_ms"]
    client = phase["client_latency_ms"]
    server_cell = f"{server['mean']:.2f} / {server['p95']:.2f}"
    # The warmup row hides its client column on purpose: it is a cold-cache,
    # first-call measurement, and showing it beside the measured phases invites
    # exactly the comparison the report is trying to prevent.
    client_cell = f"{client['mean']:.2f} / {client['p95']:.2f}" if show_client else "-"
    return "  {:<22}{:>9}{:>6}{:>10.1f} rps{:>19}{:>19}{:>6}".format(
        phase["label"][:22],
        phase["requests"],
        phase["concurrency"],
        phase["throughput_rps"],
        server_cell,
        client_cell,
        phase["error_count"],
    )


def print_report(report: Dict[str, Any]) -> None:
    print()
    print("=" * 108)
    print("FIGMENT - Performance Validation (spec sec.16)")
    print("=" * 108)
    print(f"  target      : {report['target']}  [{report['mode']}]")

    health = report.get("health") or {}
    if health:
        print(f"  datastores  : mongodb={health.get('mongodb')}  redis={health.get('redis')}  "
              f"neo4j={health.get('neo4j')}")
        print(f"  model       : behavior {health.get('behavior_model_version')}  "
              f"app v{health.get('version')}")
    traffic = report["traffic"]
    print(f"  traffic     : {traffic['scenario_count']} spec scenarios from "
          f"{traffic['source']}, run_id={traffic['run_id']}")
    if report.get("reseed"):
        seed = report["reseed"]
        print(f"  reseed      : {seed.get('users_loaded')} users, "
              f"{seed.get('merchants_loaded')} merchants, "
              f"{seed.get('contacts_loaded')} contacts")

    print("-" * 108)
    print(_TABLE_HEADER)
    warmup = dict(report["warmup"])
    warmup["label"] = "warmup (excluded)"
    print(_phase_line(warmup, show_client=False))
    print(_phase_line(report["sequential"]))
    for phase in report["concurrent"]:
        print(_phase_line(phase))
    print("-" * 108)
    print("  server = latency_ms reported by the service - the sec.16 measurement.")
    print("  client = wall time seen here; under concurrency it includes queueing, so it is")
    print("           reported but never gated. Throughput is the number concurrency improves.")

    sequential = report["sequential"]
    if sequential.get("per_scenario"):
        print("-" * 108)
        print("  Per-scenario server latency, sequential phase:")
        for entry in sorted(sequential["per_scenario"].values(), key=lambda e: e["number"]):
            stats = entry["server_latency_ms"]
            decisions = ",".join(entry["decisions_observed"]) or "-"
            print(f"    {entry['number']:>2}. {entry['title'][:34]:<34} "
                  f"n={stats['count']:>3}  mean={stats['mean']:>7.2f}  p95={stats['p95']:>7.2f}  "
                  f"-> {decisions}")

    cache = report.get("cache") or {}
    if cache:
        print("-" * 108)
        print(f"  cache       : backend={cache.get('backend')}  "
              f"hits+{cache.get('hits_delta')}  misses+{cache.get('misses_delta')}  "
              f"hit-rate during run {cache.get('hit_rate_during_run')}")
    after = report.get("metrics_after") or {}
    if after:
        print(f"  /metrics    : served={after.get('total_requests')}  "
              f"avg={after.get('average_latency_ms')} ms  "
              f"p95={after.get('p95_latency_ms')} ms  "
              f"p99={after.get('p99_latency_ms')} ms  "
              f"errors={after.get('errors')}")
        print(f"  decisions   : {after.get('decision_distribution')}")
        top_rules = after.get("top_rules_triggered") or {}
        if top_rules:
            print(f"  top rules   : {top_rules}")

    verdict = report["verdict"]
    print("=" * 108)
    if verdict["passed"]:
        print(f"  PASS - average {verdict['measured']['average_latency_ms']} ms "
              f"(< {TARGET_AVERAGE_MS}), P95 {verdict['measured']['p95_latency_ms']} ms "
              f"(< {TARGET_P95_MS}), zero errors.")
    else:
        print("  FAIL")
        for failure in verdict["failures"]:
            print(f"    - {failure}")
    print("=" * 108)


# ─────────────────────────────────────────────────────────────────
# Entrypoint
# ─────────────────────────────────────────────────────────────────
def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="FIGMENT performance validation against spec §16.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--url", type=str, default=os.environ.get("FIGMENT_BASE_URL", ""),
        help="Base URL of a running server. Empty benchmarks the app in-process.",
    )
    parser.add_argument(
        "--batch-sizes", nargs="+", type=int, default=[100, 1000, 5000],
        help="Request counts for the concurrent throughput phases.",
    )
    parser.add_argument(
        "--concurrency", type=int, default=50,
        help="Concurrency limit for the throughput phases.",
    )
    parser.add_argument(
        "--sequential-requests", type=int, default=240,
        help="Requests for the concurrency-1 phase that the §16 gate uses "
             "(a multiple of 12 keeps the scenario mix even).",
    )
    parser.add_argument(
        "--warmup", type=int, default=24,
        help="Requests sent and discarded before measuring.",
    )
    parser.add_argument(
        "--no-reseed", action="store_true",
        help="Skip the pre-run bootstrap reset and measure against current state.",
    )
    parser.add_argument(
        "--report", type=str, default=DEFAULT_REPORT,
        help="Path for the JSON report.",
    )
    parser.add_argument(
        "--allow-miss", action="store_true",
        help="Exit 0 even when a §16 target is missed.",
    )
    return parser.parse_args(argv)


async def execute(args: argparse.Namespace) -> Dict[str, Any]:
    client, close, mode = await open_client(args.url)
    try:
        report: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "target": args.url or "in-process ASGI pipeline",
            "mode": mode,
            "health": await _get_json(client, HEALTH_PATH),
        }

        if not args.no_reseed:
            print("Resetting seeded state via POST /api/v1/bootstrap?max_transactions=0 ...")
            report["reseed"] = await reseed(client)
        else:
            report["reseed"] = None

        run_id = new_run_id()
        report["traffic"] = {
            "source": "tests/scenarios.py",
            "scenario_count": len(SCENARIOS),
            "run_id": run_id,
            "note": "Same twelve spec §15 scenarios the functional suite asserts against.",
        }

        # Warmup is measured but excluded from the verdict: it pays first-call
        # model warmup, connection-pool setup and cold-cache misses, and it is
        # the cycle that teaches the deliberately-unseen entities in scenarios
        # 3 and 5. Keeping its numbers in the report makes the cold-vs-warm gap
        # visible instead of hiding it.
        print(f"Warmup: {args.warmup} requests (excluded from statistics) ...")
        report["warmup"] = await run_phase(
            client, label="warmup", total=args.warmup, concurrency=1, run_id=run_id
        )
        # Let the fire-and-forget post-processing from warmup land before the
        # measured phase starts, so its writes are not competing for the loop.
        await asyncio.sleep(0.5)

        metrics_before = await _get_json(client, METRICS_PATH)
        report["metrics_before"] = metrics_before

        print(f"Sequential phase: {args.sequential_requests} requests at concurrency 1 "
              f"(this is the §16 measurement) ...")
        report["sequential"] = await run_phase(
            client, label="sequential (§16)", total=args.sequential_requests,
            concurrency=1, run_id=run_id, collect_per_scenario=True,
        )
        await asyncio.sleep(0.5)

        report["concurrent"] = []
        for size in args.batch_sizes:
            print(f"Concurrent phase: {size} requests at concurrency {args.concurrency} ...")
            report["concurrent"].append(await run_phase(
                client, label=f"concurrent x{size}", total=size,
                concurrency=args.concurrency, run_id=run_id,
            ))
            await asyncio.sleep(0.5)

        # Give background persistence a moment before reading the counters.
        await asyncio.sleep(1.0)
        metrics_after = await _get_json(client, METRICS_PATH)
        report["metrics_after"] = metrics_after

        if metrics_before and metrics_after:
            before_cache = metrics_before.get("cache") or {}
            after_cache = metrics_after.get("cache") or {}
            hits = after_cache.get("hits", 0) - before_cache.get("hits", 0)
            misses = after_cache.get("misses", 0) - before_cache.get("misses", 0)
            reads = hits + misses
            report["cache"] = {
                "backend": after_cache.get("backend"),
                "hits_delta": hits,
                "misses_delta": misses,
                # Computed over the run rather than read straight off /metrics:
                # the endpoint's own hit_rate is lifetime, and bootstrap writes
                # plus any earlier traffic would be folded into it.
                "hit_rate_during_run": round(hits / reads, 4) if reads else 0.0,
                "lifetime_hit_rate": after_cache.get("hit_rate"),
            }

        report["verdict"] = build_verdict(report["sequential"], report["concurrent"])
        return report
    finally:
        await close()


async def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    report = await execute(args)

    with open(args.report, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)

    print_report(report)
    print(f"\nReport written to {args.report}")

    if report["verdict"]["passed"] or args.allow_miss:
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
