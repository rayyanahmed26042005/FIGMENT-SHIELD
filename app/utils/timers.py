"""
FIGMENT Timers — Performance measurement decorators and utilities.
"""

import time
import functools
from typing import Any, Callable
from app.utils.logger import get_logger

logger = get_logger(__name__)


class Timer:
    """Context manager for measuring execution time."""

    def __init__(self, name: str = "operation"):
        self.name = name
        self.elapsed_ms: float = 0.0

    def __enter__(self):
        self.start = time.perf_counter()
        return self

    def __exit__(self, *args):
        self.elapsed_ms = (time.perf_counter() - self.start) * 1000


def timed(func: Callable) -> Callable:
    """
    Decorator that measures and logs function execution time.
    Works with both sync and async functions.
    """
    if _is_coroutine(func):
        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs) -> Any:
            start = time.perf_counter()
            result = await func(*args, **kwargs)
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.info(f"{func.__name__} completed in {elapsed_ms:.2f}ms")
            return result
        return async_wrapper
    else:
        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs) -> Any:
            start = time.perf_counter()
            result = func(*args, **kwargs)
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.info(f"{func.__name__} completed in {elapsed_ms:.2f}ms")
            return result
        return sync_wrapper


def _is_coroutine(func: Callable) -> bool:
    """Check if a function is a coroutine function."""
    import asyncio
    return asyncio.iscoroutinefunction(func)
