"""
FIGMENT Middleware — Trace ID Logging & Prediction Audit Trail.
Attaches a unique Trace ID to every request and logs prediction metadata.
"""

import uuid
import time
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from app.utils.logger import get_logger

logger = get_logger("figment.middleware")


class TraceLoggingMiddleware(BaseHTTPMiddleware):
    """
    Adds a unique X-Trace-ID header to every request/response.
    Logs request method, path, latency, and status code.
    Prediction endpoints additionally log agent scores, decision, and risk score.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        trace_id = str(uuid.uuid4())
        request.state.trace_id = trace_id

        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

        response.headers["X-Trace-ID"] = trace_id
        response.headers["X-Latency-Ms"] = str(elapsed_ms)

        logger.info(
            f"[{trace_id}] {request.method} {request.url.path} "
            f"→ {response.status_code} ({elapsed_ms}ms)"
        )

        return response
