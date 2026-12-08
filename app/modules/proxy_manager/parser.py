"""Proxy parser supporting HTTP/HTTPS/SOCKS5 formats from TXT/CSV/manual input."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

from app.core.exceptions import ValidationError
from app.models.proxy import ProxyScheme

_VALID_SCHEMES = {s.value for s in ProxyScheme}


@dataclass
class ParsedProxy:
    scheme: str
    host: str
    port: int
    username: str = ""
    password: str = ""
    label: str = ""
    country_code: str = ""


def parse_proxy_line(line: str, default_scheme: str = "http") -> ParsedProxy:
    """Parse proxy strings in any standard format:
    - scheme://user:pass@host:port
    - scheme://host:port
    - host:port:user:pass (supports colons in password)
    - host:port
    """
    raw = str(line or "").strip()
    if not raw or raw.startswith("#"):
        raise ValidationError("Empty or comment proxy line.")

    if "://" in raw:
        parsed = urlparse(raw)
        scheme = parsed.scheme.lower()
        if scheme not in _VALID_SCHEMES:
            raise ValidationError(f"Unsupported proxy protocol '{scheme}'.")
        if not parsed.hostname or not parsed.port:
            raise ValidationError("Proxy URL must include host and port.")
        return ParsedProxy(
            scheme=scheme,
            host=parsed.hostname,
            port=int(parsed.port),
            username=unquote(parsed.username or ""),
            password=unquote(parsed.password or ""),
        )

    parts = raw.split(":", 3)
    if len(parts) < 2:
        raise ValidationError("Proxy must be formatted as host:port or host:port:user:pass.")
    host = parts[0].strip()
    try:
        port = int(parts[1].strip())
    except ValueError as exc:
        raise ValidationError("Proxy port must be an integer.") from exc
    if not host or not (1 <= port <= 65535):
        raise ValidationError("Invalid proxy host or port range (1-65535).")

    username = parts[2].strip() if len(parts) >= 3 else ""
    password = parts[3] if len(parts) == 4 else ""
    scheme = default_scheme.lower() if default_scheme.lower() in _VALID_SCHEMES else "http"
    return ParsedProxy(scheme=scheme, host=host, port=port, username=username, password=password)


def parse_proxy_file(file_path: Path) -> list[ParsedProxy]:
    """Import proxies from TXT or CSV files."""
    path = Path(file_path)
    if not path.is_file():
        raise ValidationError(f"Proxy import file not found: {path}")

    results: list[ParsedProxy] = []
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            fieldnames = {f.strip().lower() for f in (reader.fieldnames or [])}
            if {"host", "port"} <= fieldnames:
                for row in reader:
                    norm = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
                    host = norm.get("host", "")
                    port_str = norm.get("port", "")
                    if not host or not port_str:
                        continue
                    scheme = (norm.get("scheme") or norm.get("protocol") or "http").lower()
                    if scheme not in _VALID_SCHEMES:
                        continue
                    port = int(port_str)
                    if not (1 <= port <= 65535):
                        continue
                    results.append(
                        ParsedProxy(
                            scheme=scheme,
                            host=host,
                            port=port,
                            username=norm.get("username") or norm.get("user") or "",
                            password=norm.get("password") or norm.get("pass") or "",
                            label=norm.get("label") or "",
                            country_code=(norm.get("country") or norm.get("country_code") or "").upper()[:8],
                        )
                    )
                return results
            # Fallback to single-column CSV
            fh.seek(0)
            for row_list in csv.reader(fh):
                if not row_list:
                    continue
                try:
                    results.append(parse_proxy_line(row_list[0]))
                except ValidationError:
                    continue
        return results

    # TXT line-by-line
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        try:
            results.append(parse_proxy_line(line))
        except ValidationError:
            continue
    return results
