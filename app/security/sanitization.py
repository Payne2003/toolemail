"""Input validation, domain/URL normalization, and CSV/Excel formula injection protection."""

from __future__ import annotations

import re
from urllib.parse import urlparse

from app.core.exceptions import ValidationError

_DOMAIN_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_csv_cell(value: object) -> str:
    """Neutralize CSV/Excel formula injection payloads (DDE / macro formulas).

    Any string starting with '=', '+', '-', '@', tab, or CR (even after leading spaces)
    is prefixed with a single quote so spreadsheet engines treat it strictly as literal text.
    """
    if value is None:
        return ""
    text = str(value)
    stripped = text.lstrip(" ")
    if stripped and stripped[0] in _FORMULA_PREFIXES:
        return "'" + text
    if text and text[0] in _FORMULA_PREFIXES:
        return "'" + text
    return text


def sanitize_excel_cell(value: object) -> str:
    """Neutralize Excel cell formula injection before writing via openpyxl."""
    return sanitize_csv_cell(value)


def normalize_domain(raw: str) -> str:
    """Extract and validate a clean lowercase domain name from a raw domain or URL."""
    text = str(raw or "").strip().lower()
    if not text:
        raise ValidationError("Domain must not be empty.")

    if "://" in text:
        parsed = urlparse(text)
        host = parsed.hostname or ""
    else:
        # Strip path/query/port if pasted without scheme
        candidate = text.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
        host = candidate.split(":", 1)[0]

    host = host.strip().rstrip(".")
    if host.startswith("www.") and host.count(".") >= 2:
        host = host[4:]

    if len(host) > 253 or "." not in host:
        raise ValidationError(f"Invalid domain: {raw}")

    labels = host.split(".")
    if len(labels[-1]) < 2 or not labels[-1].isalpha():
        raise ValidationError(f"Invalid top-level domain: {raw}")

    for label in labels:
        if not _DOMAIN_LABEL_RE.match(label):
            raise ValidationError(f"Invalid domain label '{label}' in '{raw}'")

    return host


def normalize_url(raw: str) -> str:
    """Normalize a domain or URL into an explicit http(s) URL."""
    text = str(raw or "").strip()
    if not text:
        raise ValidationError("URL must not be empty.")
    if "://" not in text:
        domain = normalize_domain(text)
        return f"https://{domain}"
    parsed = urlparse(text)
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValidationError(f"Unsupported URL scheme: {parsed.scheme}")
    if not parsed.hostname:
        raise ValidationError(f"URL missing hostname: {raw}")
    return text


def sanitize_filename(name: str, fallback: str = "export") -> str:
    """Sanitize a filename fragment to prevent path traversal or invalid Windows characters."""
    cleaned = _SAFE_FILENAME_RE.sub("_", str(name or "").strip()).strip("._")
    return cleaned[:80] if cleaned else fallback
