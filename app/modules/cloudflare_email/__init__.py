"""Cloudflare Email Routing Manager module for xaykenhyoutube.vn and authorized domains."""

from app.modules.cloudflare_email.client import CLOUDFLARE_API_BASE, CloudflareEmailClient
from app.modules.cloudflare_email.models import (
    BulkGenerateRequest,
    BulkGenerateResult,
    CatchAllRule,
    CloudflareDnsCheck,
    CloudflareDomainOverview,
    DestinationAddress,
    EmailRoutingLogEntry,
    RoutingRule,
    TokenVerifyResult,
)
from app.modules.cloudflare_email.service import CloudflareEmailService

__all__ = [
    "CLOUDFLARE_API_BASE",
    "BulkGenerateRequest",
    "BulkGenerateResult",
    "CatchAllRule",
    "CloudflareDnsCheck",
    "CloudflareDomainOverview",
    "CloudflareEmailClient",
    "CloudflareEmailService",
    "DestinationAddress",
    "EmailRoutingLogEntry",
    "RoutingRule",
    "TokenVerifyResult",
]
