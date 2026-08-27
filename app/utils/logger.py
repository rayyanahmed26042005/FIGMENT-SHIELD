"""
FIGMENT Logger — Structured JSON logging with correlation IDs.
"""

import logging
import json
import sys
from datetime import datetime, timezone
from typing import Optional


class JSONFormatter(logging.Formatter):
    """Formats log records as JSON for structured logging."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Add correlation ID if present
        if hasattr(record, "correlation_id"):
            log_entry["correlation_id"] = record.correlation_id

        # Add transaction ID if present
        if hasattr(record, "transaction_id"):
            log_entry["transaction_id"] = record.transaction_id

        # Add extra fields
        if hasattr(record, "extra_data"):
            log_entry["data"] = record.extra_data

        # Add exception info
        if record.exc_info and record.exc_info[0] is not None:
            log_entry["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_entry)


def get_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    """
    Create a logger with structured JSON output.

    Args:
        name: Logger name (typically module __name__).
        level: Logging level.

    Returns:
        Configured logger instance.
    """
    logger = logging.getLogger(name)

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JSONFormatter())
        logger.addHandler(handler)
        logger.setLevel(level)
        logger.propagate = False

    return logger


def log_transaction(
    logger: logging.Logger,
    transaction_id: str,
    message: str,
    level: int = logging.INFO,
    **kwargs,
) -> None:
    """Log a message with transaction context."""
    extra = {"transaction_id": transaction_id}
    if kwargs:
        extra["extra_data"] = kwargs
    logger.log(level, message, extra=extra)
