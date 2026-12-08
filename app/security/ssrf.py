"""SSRF, DNS rebinding, and unsafe redirect protection for all outbound HTTP requests."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
import ssl
from collections.abc import Callable
from urllib.parse import urljoin, urlparse

import certifi
import httpx

from app.core.exceptions import AccessDeniedBySourceError, SSRFBlockedError


def tls_ssl_context() -> ssl.SSLContext:
    """Return a strict TLS SSLContext backed by certifi CA roots."""
    return ssl.create_default_context(cafile=certifi.where())

ALLOWED_SCHEMES = frozenset({"http", "https"})

BLOCKED_HOSTNAMES = frozenset({
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "ip6-loopback",
    "metadata.google.internal",
    "metadata.goog",
    "metadata",
    "instance-data",
})

BLOCKED_HOST_SUFFIXES = (
    ".localhost",
    ".local",
    ".internal",
    ".home.arpa",
    ".lan",
)

# CGNAT 100.64.0.0/10 & AWS/Cloud metadata IPv6 fd00:ec2::254/128
_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")
_CLOUD_META_V4 = ipaddress.ip_network("169.254.0.0/16")
_ALIBABA_META_V4 = ipaddress.ip_network("100.100.100.200/32")
_AWS_META_V6 = ipaddress.ip_network("fd00:ec2::254/128")


def is_ip_blocked(ip_str: str) -> bool:
    """Return True if an IPv4 or IPv6 address belongs to any private, loopback, link-local, or cloud metadata range."""
    try:
        addr = ipaddress.ip_address(ip_str.strip().split("%")[0])
    except ValueError:
        return True

    # Unwrap IPv4-mapped IPv6 (e.g. ::ffff:127.0.0.1)
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped

    if (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    ):
        return True

    if isinstance(addr, ipaddress.IPv4Address):
        if addr in _CGNAT_NET or addr in _CLOUD_META_V4 or addr in _ALIBABA_META_V4:
            return True
    elif isinstance(addr, ipaddress.IPv6Address) and addr in _AWS_META_V6:
        return True

    return False


def validate_public_url(
    url: str,
    *,
    resolver: Callable[[str, int], list[tuple]] | None = None,
    allow_loopback_for_tests: bool = False,
) -> tuple[str, list[str]]:
    """Validate URL scheme, hostname, and resolved IP addresses against SSRF & DNS rebinding.

    Returns (normalized_url, resolved_ips).
    Raises SSRFBlockedError if blocked.
    """
    raw = str(url or "").strip()
    if not raw:
        raise SSRFBlockedError("Empty URL is not allowed.")

    parsed = urlparse(raw)
    scheme = parsed.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise SSRFBlockedError(f"Unsupported URL scheme '{scheme}'. Only HTTP/HTTPS are permitted.")

    if parsed.username or parsed.password:
        raise SSRFBlockedError("Embedded credentials in target URLs are blocked.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise SSRFBlockedError("URL is missing a valid hostname.")

    port = parsed.port or (443 if scheme == "https" else 80)

    if not allow_loopback_for_tests:
        if hostname in BLOCKED_HOSTNAMES or any(hostname.endswith(s) for s in BLOCKED_HOST_SUFFIXES):
            raise SSRFBlockedError(f"Blocked internal/reserved hostname: {hostname}")

        # Direct IP literal check before DNS lookup
        try:
            ipaddress.ip_address(hostname)
            if is_ip_blocked(hostname):
                raise SSRFBlockedError(f"Blocked internal/private/metadata IP address: {hostname}")
            return raw, [hostname]
        except ValueError:
            pass

    resolve_fn = resolver or (lambda h, p: socket.getaddrinfo(h, p, type=socket.SOCK_STREAM))
    try:
        infos = resolve_fn(hostname, port)
    except OSError as exc:
        raise SSRFBlockedError(f"DNS resolution failed for {hostname}: {exc}") from exc

    resolved_ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        ip_str = str(sockaddr[0])
        if ip_str not in resolved_ips:
            resolved_ips.append(ip_str)
        if not allow_loopback_for_tests and is_ip_blocked(ip_str):
            raise SSRFBlockedError(
                f"Hostname '{hostname}' resolved to blocked IP '{ip_str}' (SSRF/DNS rebinding protection)."
            )

    if not resolved_ips:
        raise SSRFBlockedError(f"Hostname '{hostname}' did not resolve to any valid IP address.")

    return raw, resolved_ips


class SSRFGuard:
    """Safe async HTTP requester enforcing TLS verification, SSRF checks, and per-hop redirect validation."""

    def __init__(
        self,
        *,
        timeout: float = 15.0,
        max_redirects: int = 5,
        user_agent: str = "HanaMediaEmailFinderPro/1.0 (+https://hanamedia.vn; compliant B2B crawler)",
        allow_loopback_for_tests: bool = False,
    ) -> None:
        self.timeout = timeout
        self.max_redirects = max_redirects
        self.user_agent = user_agent
        self.allow_loopback_for_tests = allow_loopback_for_tests

    async def get(
        self,
        url: str,
        *,
        proxy_url: str | None = None,
        headers: dict[str, str] | None = None,
        resolver: Callable[[str, int], list[tuple]] | None = None,
    ) -> httpx.Response:
        """Fetch URL safely, validating initial URL and every redirect hop against SSRF & DNS rebinding."""
        current_url = url
        req_headers = {"User-Agent": self.user_agent}
        if headers:
            req_headers.update(headers)

        client_kwargs: dict = {
            "verify": tls_ssl_context(),
            "timeout": httpx.Timeout(self.timeout),
            "follow_redirects": False,
        }
        if proxy_url:
            client_kwargs["proxy"] = proxy_url

        async with httpx.AsyncClient(**client_kwargs) as client:
            for _hop in range(self.max_redirects + 1):
                # Re-resolve & validate before EVERY hop to prevent DNS rebinding & internal redirect
                await asyncio.to_thread(
                    validate_public_url,
                    current_url,
                    resolver=resolver,
                    allow_loopback_for_tests=self.allow_loopback_for_tests,
                )
                response = await client.get(current_url, headers=req_headers)

                if response.status_code in (401, 403, 429):
                    raise AccessDeniedBySourceError(
                        f"Source denied access ({response.status_code}) for {current_url}"
                    )

                if response.is_redirect and "location" in response.headers:
                    next_url = urljoin(str(response.url), response.headers["location"])
                    current_url = next_url
                    continue

                return response

        raise SSRFBlockedError(f"Exceeded maximum safe redirects ({self.max_redirects}) for {url}")
