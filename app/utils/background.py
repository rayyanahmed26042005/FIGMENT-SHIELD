"""
FIGMENT Utils — safe fire-and-forget task scheduling.

``asyncio.create_task`` returns a task the event loop holds only a *weak*
reference to. If the caller discards that return value — which is the whole point
of fire-and-forget — nothing is keeping the task alive, and CPython is free to
garbage-collect it while it is still suspended on an await. The stdlib docs are
explicit about this: "Save a reference to the result of this function, to avoid a
task disappearing mid-execution."

FIGMENT's entire durable write path runs inside such a task: the fraud log, the
transaction record, the interaction event, the velocity counters and the ALLOW
baseline learning. Losing one is silent — the API has already answered 200 — and
shows up as persistence that is mysteriously flaky under load rather than as a
bug with a stack trace.

``spawn`` holds a strong reference until the task completes and logs anything it
raises. The logging matters independently: without a done-callback, an exception
inside a discarded task surfaces only when the task is collected, as an
"exception was never retrieved" warning at an unrelated point in the log.
"""

from __future__ import annotations

import asyncio
from typing import Any, Coroutine, Set

from app.utils.logger import get_logger

logger = get_logger(__name__)

# Module-level rather than per-service: the set exists to keep tasks reachable,
# and a single registry also makes "how much work is still in flight" answerable
# for /metrics and for a graceful shutdown.
_TASKS: Set["asyncio.Task[Any]"] = set()


def spawn(coro: Coroutine[Any, Any, Any], *, name: str) -> "asyncio.Task[Any]":
    """Schedule ``coro`` in the background, retained and with errors logged."""
    task = asyncio.create_task(coro, name=name)
    _TASKS.add(task)
    task.add_done_callback(_on_done)
    return task


def _on_done(task: "asyncio.Task[Any]") -> None:
    _TASKS.discard(task)
    if task.cancelled():
        return
    error = task.exception()
    if error is not None:
        logger.error("Background task %s failed: %r", task.get_name(), error)


def pending_count() -> int:
    """Background tasks still in flight.

    Exposed on ``/metrics`` because it is the one number that distinguishes "the
    write has not happened yet" from "the write was lost" — the two look
    identical from the outside, and only the second is a bug.
    """
    return len(_TASKS)


async def drain(timeout: float = 5.0) -> int:
    """Wait for in-flight background work, returning how many did not finish.

    Called on shutdown so stopping the service does not abandon writes the API
    has already acknowledged with a 200.
    """
    if not _TASKS:
        return 0
    _, still_pending = await asyncio.wait(set(_TASKS), timeout=timeout)
    if still_pending:
        logger.warning(
            "Shutting down with %d background task(s) unfinished after %.1fs.",
            len(still_pending), timeout,
        )
    return len(still_pending)
