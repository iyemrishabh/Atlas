"""Structured JSON logging with correlation IDs.

All Atlas Lambda functions use this logger to produce structured JSON logs
that include lob_id and deployment_id for filtering in CloudWatch Insights.

Usage:
    from atlas.common.logger import get_logger

    logger = get_logger(__name__)
    logger.set_correlation(lob_id="cost-optimization", deployment_id="dep-abc123")
    logger.info("Deployment started", extra={"target_count": 60})
"""

from __future__ import annotations

import json
import logging
import sys
from typing import Any


class StructuredJsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON for CloudWatch."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry: dict[str, Any] = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Add correlation IDs if present
        for key in ("lob_id", "deployment_id", "account_id", "component_name"):
            value = getattr(record, key, None)
            if value:
                log_entry[key] = value

        # Add any extra fields passed via extra={}
        if hasattr(record, "_extra_fields"):
            log_entry.update(record._extra_fields)

        # Add exception info if present
        if record.exc_info and record.exc_info[1]:
            log_entry["error"] = {
                "type": type(record.exc_info[1]).__name__,
                "message": str(record.exc_info[1]),
            }

        return json.dumps(log_entry, default=str)


class AtlasLogger:
    """Wrapper around stdlib logger with correlation ID support."""

    def __init__(self, name: str) -> None:
        self._logger = logging.getLogger(name)
        self._correlation: dict[str, str] = {}

    def set_correlation(self, **kwargs: str) -> None:
        """Set correlation IDs that will be included in all subsequent logs.

        Args:
            lob_id: Line of Business identifier
            deployment_id: Deployment identifier
            account_id: Target AWS account
            component_name: Component being deployed
        """
        self._correlation = {k: v for k, v in kwargs.items() if v}

    def clear_correlation(self) -> None:
        """Clear all correlation IDs."""
        self._correlation = {}

    def _log(
        self,
        level: int,
        message: str,
        extra: dict[str, Any] | None = None,
        exc_info: bool = False,
    ) -> None:
        """Internal log method that injects correlation IDs."""
        log_extra: dict[str, Any] = {**self._correlation}
        if extra:
            log_extra["_extra_fields"] = extra
        # Merge correlation IDs into extra so the formatter can access them
        self._logger.log(level, message, extra=log_extra, exc_info=exc_info)

    def debug(self, message: str, extra: dict[str, Any] | None = None) -> None:
        self._log(logging.DEBUG, message, extra)

    def info(self, message: str, extra: dict[str, Any] | None = None) -> None:
        self._log(logging.INFO, message, extra)

    def warning(self, message: str, extra: dict[str, Any] | None = None) -> None:
        self._log(logging.WARNING, message, extra)

    def error(
        self,
        message: str,
        extra: dict[str, Any] | None = None,
        exc_info: bool = False,
    ) -> None:
        self._log(logging.ERROR, message, extra, exc_info)

    def critical(
        self,
        message: str,
        extra: dict[str, Any] | None = None,
        exc_info: bool = False,
    ) -> None:
        self._log(logging.CRITICAL, message, extra, exc_info)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger with structured JSON output.

    Call this once at Lambda cold start or application startup.
    """
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Remove existing handlers to avoid duplicate output in Lambda
    root_logger.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(StructuredJsonFormatter())
    root_logger.addHandler(handler)


def get_logger(name: str) -> AtlasLogger:
    """Get a structured logger instance for a module.

    Args:
        name: Typically __name__ of the calling module.

    Returns:
        AtlasLogger with correlation ID support.
    """
    return AtlasLogger(name)
