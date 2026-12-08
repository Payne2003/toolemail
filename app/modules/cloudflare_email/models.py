"""Typed Pydantic models for Cloudflare Email Routing management."""

from __future__ import annotations

from pydantic import BaseModel, Field


class TokenVerifyResult(BaseModel):
    valid: bool
    status: str = ""
    token_id: str = ""
    message: str = ""


class CloudflareDnsCheck(BaseModel):
    record_type: str
    name: str
    content: str
    priority: int | None = None
    ttl: int | None = None


class CloudflareDomainOverview(BaseModel):
    domain: str
    zone_id: str
    account_id: str
    account_name: str = ""
    zone_status: str = ""
    routing_enabled: bool = False
    routing_status: str = ""
    skip_wizard: bool = False
    name_servers: list[str] = Field(default_factory=list)
    dns_records: list[CloudflareDnsCheck] = Field(default_factory=list)


class DestinationAddress(BaseModel):
    address_id: str
    email: str
    verified: bool = False
    verified_at: str = ""
    created_at: str = ""
    status: str = "PENDING"


class RoutingRule(BaseModel):
    rule_id: str
    name: str = ""
    enabled: bool = True
    priority: int = 0
    match_type: str = "literal"
    custom_address: str = ""
    action_type: str = "forward"
    destinations: list[str] = Field(default_factory=list)


class EmailRoutingLogEntry(BaseModel):
    timestamp: str = ""
    from_address: str = ""
    to_address: str = ""
    status: str = ""
    action: str = ""
    spf: str = ""
    dkim: str = ""
    dmarc: str = ""
    error_detail: str = ""
