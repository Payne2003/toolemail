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


class CatchAllRule(BaseModel):
    rule_id: str = ""
    name: str = ""
    enabled: bool = False
    action_type: str = "drop"
    destinations: list[str] = Field(default_factory=list)


class BulkGenerateRequest(BaseModel):
    domain: str = "xaykenhyoutube.vn"
    prefix: str = "project"
    count: int = Field(default=100, ge=1, le=5000)
    start_index: int = Field(default=1, ge=1, le=999999)
    naming_style: str = "SEQUENTIAL"  # SEQUENTIAL | RANDOM
    mode: str = "CATCH_ALL"  # CATCH_ALL | CLOUDFLARE_API
    destination_email: str
    zone_id: str = ""
    auto_enable_catch_all: bool = True


class BulkGenerateResult(BaseModel):
    domain: str
    mode: str
    naming_style: str
    destination_email: str
    requested_count: int
    created_count: int
    skipped_duplicates: int
    failed_count: int = 0
    catch_all_configured: bool = False
    generated_emails: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)

