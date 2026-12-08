"""Proxy management: parsing, health checking, geolocation verification, and strict enforcement."""

from app.modules.proxy_manager.checker import ProxyCheckResult, ProxyManagerService
from app.modules.proxy_manager.parser import ParsedProxy, parse_proxy_file, parse_proxy_line

__all__ = [
    "ParsedProxy",
    "ProxyCheckResult",
    "ProxyManagerService",
    "parse_proxy_file",
    "parse_proxy_line",
]
