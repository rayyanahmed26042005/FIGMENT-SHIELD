"""
FIGMENT API — Metrics Endpoint.
Exposes performance, operational metrics, and decision distribution.

Latency and decision counts come from in-process counters (``app.utils.metrics``)
rather than from a scan of ``fraud_logs``. See that module for why. Durable
totals still come from MongoDB, but only as a single ``count`` — never a fetch.
"""

from fastapi import APIRouter, Depends

from app.config import settings
from app.dependencies import get_transaction_service, get_redis
from app.models.model_registry import registry
from app.utils.background import pending_count
from app.utils.metrics import collector

router = APIRouter()


@router.get(
    "/metrics",
    summary="System Performance & Decision Metrics",
    description=(
        "Request throughput, latency (average/P50/P95/P99) measured on the "
        "serving path, decision distribution, most-triggered rules, cache hit "
        "rate, and active model versions."
    ),
)
async def get_metrics(
    service=Depends(get_transaction_service),
    redis=Depends(get_redis),
):
    """Return runtime performance and decision metrics."""
    snapshot = collector.snapshot()
    latency = snapshot["latency_ms"]
    decisions = snapshot["decisions"]
    model_status = registry.get_status()

    # A count, not a fetch: this is the durable all-time total, whereas the
    # counters above describe the current process.
    stored_transactions = await service.transaction_repo.get_transaction_count()

    return {
        # ── Spec §16 performance targets ───────────────────────
        "average_latency_ms": latency["average"],
        "p50_latency_ms": latency["p50"],
        "p95_latency_ms": latency["p95"],
        "p99_latency_ms": latency["p99"],
        "max_latency_ms": latency["max"],
        "latency_sample_size": latency["sample_size"],
        "target_average_latency_ms": 10.0,
        "target_p95_latency_ms": 20.0,
        "meets_latency_target": bool(
            latency["sample_size"]
            and latency["average"] < 10.0
            and latency["p95"] < 20.0
        ),
        # ── Throughput & decisions ─────────────────────────────
        "total_requests": snapshot["total_analyses"],
        "total_stored_transactions": stored_transactions,
        "errors": snapshot["errors"],
        "allow_count": decisions.get("ALLOW", 0),
        "challenge_count": decisions.get("CHALLENGE", 0),
        "block_count": decisions.get("BLOCK", 0),
        "decision_distribution": decisions,
        "top_rules_triggered": snapshot["top_rules"],
        # Post-processing runs off the response path, so ``total_requests`` can
        # legitimately exceed ``total_stored_transactions`` for a moment. This
        # number is what makes that gap readable: a small non-zero value means
        # writes are in flight, while a persistent gap with zero pending here
        # means work was dropped rather than merely delayed.
        "background_tasks_pending": pending_count(),
        # ── Infrastructure ─────────────────────────────────────
        "cache_hit_rate": round(redis.hit_rate, 4),
        "cache": redis.stats,
        "uptime_seconds": snapshot["uptime_seconds"],
        "app_version": settings.app_version,
        "models_loaded": model_status["models"],
        "algorithms": model_status["algorithms"],
        "behavior_model_version": registry.get_behavior_model_version(),
        "active_weights": service.risk_engine.weights,
    }
