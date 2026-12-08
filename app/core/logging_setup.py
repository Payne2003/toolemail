"""Structured logging with mandatory credential, token, and proxy password redaction."""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_CRED_URL_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://[^:\s/@]+:)([^@\s/]+)(@)")
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-~+/]+=*", re.IGNORECASE)
_KEYVAL_SECRET_RE = re.compile(
    r"((?:password|passwd|secret|token|api_key|apikey|authorization)\s*[:=]\s*['\"]?)([^'\"\s,;}{]+)",
    re.IGNORECASE,
)
_HOST_PORT_USER_PASS_RE = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3}:\d{2,5}:[^:\s]+:)([^\s,;]+)")


def redact_secrets(text: str) -> str:
    """Redact proxy passwords, Bearer tokens, API keys, and credentials from any log or error string."""
    if not text:
        return ""
    masked = _CRED_URL_RE.sub(r"\1***REDACTED***\3", text)
    masked = _BEARER_RE.sub(r"\1***REDACTED***", masked)
    masked = _KEYVAL_SECRET_RE.sub(r"\1***REDACTED***", masked)
    masked = _HOST_PORT_USER_PASS_RE.sub(r"\1***REDACTED***", masked)
    return masked


class RedactingFilter(logging.Filter):
    """Logging filter that guarantees secrets never reach log files or consoles."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(a) if isinstance(a, str) else a
                    for a in record.args
                )
        return True


def setup_logging(logs_dir: Path, level: str = "INFO") -> logging.Logger:
    """Configure rotating file & stderr logging with secret redaction."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / "hanamedia_email_finder.log"

    root = logging.getLogger("hanamedia")
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    root.propagate = False

    if root.handlers:
        return root

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    redactor = RedactingFilter()

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.addFilter(redactor)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.addFilter(redactor)

    root.addHandler(file_handler)
    root.addHandler(console_handler)
    return root
