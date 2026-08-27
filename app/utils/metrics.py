"""
FIGMENT Utils — In-process performance and decision counters.

``/metrics`` used to answer by reading every document in ``fraud_logs`` (with a
``limit=100000``) and summing in Python. That made the observability endpoint the
slowest thing in the service, gave latency numbers that drifted as history grew,
and would have fallen over entirely on a real transaction volume.

These counters are updated on the response path instead — an increment and an
append to a bounded deque, both O(1) — so ``/metrics`` is a pure read of state
the service already has. The trade-off is deliberate: the numbers describe *this
process since it started*, not all history. That is the right scope for a latency
SLO (spec §16 asks for average and P95 of the serving path) and the durable
per-transaction record still lives in MongoDB for audit.

Nothing here needs a lock. The event loop is single-threaded, and every mutation
below is a single non-awaiting statement, so no update can interleave.
"""

from __future__ import annotations

import time
from collections import deque
from typing import Any, Deque, Dict, List

# Enough samples for a stable P95 without unbounded growth. At the spec's target
# latency this is several minutes of traffic at full tilt.
LATENCY_WINDOW = 10_000


def _percentile(ordered: List[float], fraction: float) -> float:
    """Nearest-rank percentile of an already-sorted list."""
    if not ordered:
        return 0.0
    index = min(len(ordered) - 1, max(0, int(round(fraction * (len(ordered) - 1)))))
    return ordered[index]


class MetricsCollector:
    """Rolling latency window plus monotonic decision and error counters."""

    def __init__(self, window: int = LATENCY_WINDOW):
        self._window = window
        self._latencies: Deque[float] = deque(maxlen=window)
        self._decisions: Dict[str, int] = {"ALLOW": 0, "CHALLENGE": 0, "BLOCK": 0}
        self._rules: Dict[str, int] = {}
        self._total = 0
        self._errors = 0
        self._started_at = time.time()
        self._latency_sum = 0.0

    # ── Recording ──────────────────────────────────────────────
    def record(self, decision: str, latency_ms: float, rules: Any = None) -> None:
        """Record one served analysis."""
        self._total += 1
        self._latencies.append(float(latency_ms))
        # Kept separately from the window so the reported mean covers every
        # request, not just the last ``window`` of them.
        self._latency_sum += float(latency_ms)
        key = str(decision).upper()
        self._decisions[key] = self._decisions.get(key, 0) + 1
        for rule in rules or ():
            self._rules[rule] = self._rules.get(rule, 0) + 1

    def record_error(self) -> None:
        self._errors += 1

    def reset(self) -> None:
        """Clear all counters — used by the load-test harness between phases."""
        self.__init__(self._window)

    # ── Reporting ──────────────────────────────────────────────
    def snapshot(self) -> Dict[str, Any]:
        ordered = sorted(self._latencies)
        recent = len(ordered)
        return {
            "total_analyses": self._total,
            "errors": self._errors,
            "uptime_seconds": round(time.time() - self._started_at, 2),
            "decisions": dict(self._decisions),
            "latency_ms": {
                "average_all_time": round(self._latency_sum / self._total, 2) if self._total else 0.0,
                "average": round(sum(ordered) / recent, 2) if recent else 0.0,
                "p50": round(_percentile(ordered, 0.50), 2),
                "p95": round(_percentile(ordered, 0.95), 2),
                "p99": round(_percentile(ordered, 0.99), 2),
                "min": round(ordered[0], 2) if ordered else 0.0,
                "max": round(ordered[-1], 2) if ordered else 0.0,
                "sample_size": recent,
            },
            "top_rules": dict(
                sorted(self._rules.items(), key=lambda item: item[1], reverse=True)[:10]
            ),
        }


# One collector per process, mirroring the model registry singleton.
collector = MetricsCollector()
