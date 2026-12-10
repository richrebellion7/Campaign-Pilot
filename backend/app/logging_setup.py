"""
Structured JSON logging configuration using structlog.

Role in the system : Configures machine-readable logs across FastAPI, agents, and services.
Read this after    : backend/app/config.py
Key functions      : configure_logging, get_logger, redact_secret
Design notes       : JSON output makes logs shippable to ELK later; redaction helper avoids
                     leaking API keys and truncates oversized tool payloads.
"""

import logging
import sys
from typing import Any

import structlog

MAX_LOG_FIELD_CHARS = 500


def redact_secret(value: str) -> str:
    """Mask secret strings so API keys never appear in structured logs."""
    if not value:
        return ""
    if len(value) <= 6:
        return "***"
    return f"{value[:3]}***{value[-2:]}"


def truncate_for_log(text: str, limit: int = MAX_LOG_FIELD_CHARS) -> str:
    """Truncate long tool outputs before writing them to logs."""
    if len(text) <= limit:
        return text
    return f"{text[:limit]}... [truncated {len(text) - limit} chars]"


def configure_logging(log_level: int = logging.INFO) -> None:
    """Configure standard logging and structlog JSON processors."""
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=log_level,
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> Any:
    """Return a bound structlog logger tagged with the module name."""
    return structlog.get_logger().bind(logger=name)
