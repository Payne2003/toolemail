"""Async Cloudflare API v4 & GraphQL client for Email Routing management.

Security guarantees:
- Uses least-privilege Scoped API Tokens (`Authorization: Bearer <token>`) ONLY — never Global API Key.
- Strict HTTPS with TLS verification via certifi (`tls_ssl_context()`).
- Never logs or prints API tokens.
- Strictly limited to Cloudflare Email Routing administration (no Google/YouTube account automation).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.exceptions import AppError, AuthenticationError, ConfigurationError, ValidationError
from app.core.logging_setup import redact_secrets
from app.modules.cloudflare_email.models import (
    CatchAllRule,
    CloudflareDnsCheck,
    CloudflareDomainOverview,
    DestinationAddress,
    EmailRoutingLogEntry,
    RoutingRule,
    TokenVerifyResult,
)
from app.security.ssrf import tls_ssl_context

logger = logging.getLogger("hanamedia.cloudflare_email.client")

CLOUDFLARE_API_BASE = "https://api.cloudflare.com/client/v4"


class CloudflareEmailClient:
    """Async HTTP client wrapping Cloudflare v4 Email Routing & GraphQL Analytics APIs."""

    def __init__(
        self,
        *,
        base_url: str = CLOUDFLARE_API_BASE,
        timeout: float = 20.0,
        allow_insecure_test_url: bool = False,
    ) -> None:
        self.base_url = str(base_url or CLOUDFLARE_API_BASE).strip().rstrip("/")
        self.timeout = timeout
        self.allow_insecure_test_url = allow_insecure_test_url

    def _validate_base_url(self) -> str:
        parsed = urlparse(self.base_url)
        scheme = parsed.scheme.lower()
        host = (parsed.hostname or "").lower()
        if scheme == "https":
            return self.base_url
        if scheme == "http" and self.allow_insecure_test_url and host in ("127.0.0.1", "localhost"):
            return self.base_url
        raise ConfigurationError("Cloudflare API endpoint must use HTTPS.")

    def _headers(self, api_token: str) -> dict[str, str]:
        token = str(api_token or "").strip()
        if not token:
            raise ConfigurationError(
                "Cloudflare API Token is not configured. Save a least-privilege API Token in Cloudflare Email Manager."
            )
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "HanaMediaEmailFinderPro/1.1",
        }

    async def _request(
        self,
        method: str,
        path: str,
        api_token: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        url = self._validate_base_url()
        try:
            async with httpx.AsyncClient(
                base_url=url,
                verify=tls_ssl_context(),
                timeout=httpx.Timeout(self.timeout),
                follow_redirects=False,
            ) as client:
                resp = await client.request(
                    method,
                    path,
                    params=params,
                    json=json_body,
                    headers=self._headers(api_token),
                )
        except httpx.HTTPError as exc:
            logger.error("Cloudflare API transport error: %s", redact_secrets(str(exc)))
            raise AppError(f"Cloudflare API connection failed: {type(exc).__name__}") from exc

        if resp.status_code in (401, 403):
            msg = _extract_cf_errors(resp, "Cloudflare API Token unauthorized or missing required permission.")
            raise AuthenticationError(msg)

        try:
            data = resp.json()
        except Exception as exc:  # noqa: BLE001
            raise AppError(f"Unexpected non-JSON response from Cloudflare (HTTP {resp.status_code}).") from exc

        if resp.status_code >= 400 or data.get("success") is False:
            raise AppError(_extract_cf_errors(resp, f"Cloudflare API error (HTTP {resp.status_code})."))

        return data.get("result")

    async def verify_token(self, api_token: str) -> TokenVerifyResult:
        res = await self._request("GET", "/user/tokens/verify", api_token)
        status = str((res or {}).get("status") or "")
        return TokenVerifyResult(
            valid=status.lower() == "active",
            status=status or "unknown",
            token_id=str((res or {}).get("id") or ""),
            message=f"Cloudflare API Token status: {status or 'unknown'}",
        )

    async def get_domain_overview(self, domain: str, api_token: str) -> CloudflareDomainOverview:
        clean_domain = domain.strip().lower().removeprefix("www.")
        zones = await self._request("GET", "/zones", api_token, params={"name": clean_domain})
        if not isinstance(zones, list) or not zones:
            raise ValidationError(
                f"Domain '{clean_domain}' was not found in your Cloudflare account (or token lacks Zone:Read)."
            )

        zone = zones[0]
        zone_id = str(zone.get("id") or "")
        account = zone.get("account") or {}
        account_id = str(account.get("id") or "")
        account_name = str(account.get("name") or "")

        routing = await self._request("GET", f"/zones/{zone_id}/email/routing", api_token) or {}
        dns_raw = await self._request("GET", f"/zones/{zone_id}/email/routing/dns", api_token) or []

        dns_records: list[CloudflareDnsCheck] = []
        items = dns_raw if isinstance(dns_raw, list) else (dns_raw.get("records") or [])
        for rec in items:
            if not isinstance(rec, dict):
                continue
            dns_records.append(
                CloudflareDnsCheck(
                    record_type=str(rec.get("type") or ""),
                    name=str(rec.get("name") or ""),
                    content=str(rec.get("content") or ""),
                    priority=rec.get("priority"),
                    ttl=rec.get("ttl"),
                )
            )

        return CloudflareDomainOverview(
            domain=str(zone.get("name") or clean_domain),
            zone_id=zone_id,
            account_id=account_id,
            account_name=account_name,
            zone_status=str(zone.get("status") or ""),
            routing_enabled=bool(routing.get("enabled", False)),
            routing_status=str(routing.get("status") or ("ready" if routing.get("enabled") else "disabled")),
            skip_wizard=bool(routing.get("skip_wizard", False)),
            name_servers=[str(ns) for ns in (zone.get("name_servers") or [])],
            dns_records=dns_records,
        )

    async def list_destination_addresses(self, account_id: str, api_token: str) -> list[DestinationAddress]:
        rows = await self._request(
            "GET", f"/accounts/{account_id}/email/routing/addresses", api_token, params={"per_page": 100}
        )
        results: list[DestinationAddress] = []
        for item in rows or []:
            verified_at = str(item.get("verified") or "")
            is_verified = bool(verified_at)
            results.append(
                DestinationAddress(
                    address_id=str(item.get("id") or item.get("tag") or ""),
                    email=str(item.get("email") or "").lower(),
                    verified=is_verified,
                    verified_at=verified_at,
                    created_at=str(item.get("created") or ""),
                    status="VERIFIED" if is_verified else "PENDING",
                )
            )
        return results

    async def create_destination_address(
        self, account_id: str, email: str, api_token: str
    ) -> DestinationAddress:
        item = await self._request(
            "POST",
            f"/accounts/{account_id}/email/routing/addresses",
            api_token,
            json_body={"email": email.strip().lower()},
        )
        verified_at = str((item or {}).get("verified") or "")
        is_verified = bool(verified_at)
        return DestinationAddress(
            address_id=str((item or {}).get("id") or (item or {}).get("tag") or ""),
            email=str((item or {}).get("email") or email.strip().lower()),
            verified=is_verified,
            verified_at=verified_at,
            created_at=str((item or {}).get("created") or ""),
            status="VERIFIED" if is_verified else "PENDING",
        )

    async def delete_destination_address(self, account_id: str, address_id: str, api_token: str) -> bool:
        await self._request("DELETE", f"/accounts/{account_id}/email/routing/addresses/{address_id}", api_token)
        return True

    async def list_routing_rules(self, zone_id: str, api_token: str) -> list[RoutingRule]:
        rows = await self._request(
            "GET", f"/zones/{zone_id}/email/routing/rules", api_token, params={"per_page": 100}
        )
        return [_parse_rule(item) for item in (rows or []) if isinstance(item, dict)]

    async def create_forwarding_rule(
        self,
        zone_id: str,
        *,
        custom_address: str,
        destination_email: str,
        name: str = "",
        enabled: bool = True,
        priority: int = 0,
        api_token: str,
    ) -> RoutingRule:
        payload = {
            "name": name.strip() or f"Forward {custom_address}",
            "enabled": enabled,
            "priority": int(priority),
            "matchers": [{"type": "literal", "field": "to", "value": custom_address.strip().lower()}],
            "actions": [{"type": "forward", "value": [destination_email.strip().lower()]}],
        }
        item = await self._request(
            "POST", f"/zones/{zone_id}/email/routing/rules", api_token, json_body=payload
        )
        return _parse_rule(item or {})

    async def update_routing_rule(
        self,
        zone_id: str,
        rule: RoutingRule,
        *,
        enabled: bool,
        api_token: str,
    ) -> RoutingRule:
        payload = {
            "name": rule.name or f"Forward {rule.custom_address}",
            "enabled": enabled,
            "priority": rule.priority,
            "matchers": [{"type": rule.match_type, "field": "to", "value": rule.custom_address}],
            "actions": [{"type": rule.action_type, "value": rule.destinations}],
        }
        item = await self._request(
            "PUT", f"/zones/{zone_id}/email/routing/rules/{rule.rule_id}", api_token, json_body=payload
        )
        return _parse_rule(item or {})

    async def delete_routing_rule(self, zone_id: str, rule_id: str, api_token: str) -> bool:
        await self._request("DELETE", f"/zones/{zone_id}/email/routing/rules/{rule_id}", api_token)
        return True

    async def get_catch_all_rule(self, zone_id: str, api_token: str) -> CatchAllRule:
        item = await self._request("GET", f"/zones/{zone_id}/email/routing/rules/catch_all", api_token) or {}
        return _parse_catch_all(item)

    async def update_catch_all_rule(
        self,
        zone_id: str,
        *,
        destination_email: str,
        enabled: bool = True,
        name: str = "HanaMedia Catch-All Forward",
        api_token: str,
    ) -> CatchAllRule:
        payload = {
            "name": name,
            "enabled": enabled,
            "matchers": [{"type": "all"}],
            "actions": [{"type": "forward", "value": [destination_email.strip().lower()]}],
        }
        item = await self._request(
            "PUT",
            f"/zones/{zone_id}/email/routing/rules/catch_all",
            api_token,
            json_body=payload,
        ) or {}
        return _parse_catch_all(item)

    async def get_email_logs(
        self,
        zone_id: str,
        api_token: str,
        *,
        hours: int = 24,
        limit: int = 100,
    ) -> list[EmailRoutingLogEntry]:
        """Fetch recent Email Routing delivery activity via Cloudflare GraphQL Analytics API."""
        url = self._validate_base_url()
        now = datetime.now(UTC)
        since = now - timedelta(hours=max(1, min(hours, 168)))
        query = """
        query EmailRoutingLogs($zoneTag: String!, $since: Time!, $until: Time!, $limit: Int!) {
          viewer {
            zones(filter: { zoneTag: $zoneTag }) {
              emailRoutingAdaptive(
                filter: { datetime_geq: $since, datetime_leq: $until }
                limit: $limit
                orderBy: [datetime_DESC]
              ) {
                datetime
                from
                to
                status
                action
                spf
                dkim
                dmarc
                errorDetail
              }
            }
          }
        }
        """
        variables = {
            "zoneTag": zone_id,
            "since": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "until": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "limit": max(1, min(limit, 200)),
        }
        try:
            async with httpx.AsyncClient(
                base_url=url,
                verify=tls_ssl_context(),
                timeout=httpx.Timeout(self.timeout),
                follow_redirects=False,
            ) as client:
                resp = await client.post(
                    "/graphql",
                    json={"query": query, "variables": variables},
                    headers=self._headers(api_token),
                )
        except httpx.HTTPError as exc:
            raise AppError(f"Cloudflare GraphQL logs request failed: {type(exc).__name__}") from exc

        if resp.status_code in (401, 403):
            raise AuthenticationError(
                "Cloudflare API Token lacks permission to read Email Routing Logs (Zone -> Analytics:Read)."
            )
        body = resp.json()
        if body.get("errors"):
            err_msg = "; ".join(str(e.get("message") or "") for e in body["errors"])
            raise AppError(f"Cloudflare GraphQL error: {redact_secrets(err_msg)}")

        zones = (((body.get("data") or {}).get("viewer") or {}).get("zones")) or []
        if not zones:
            return []
        raw_logs = zones[0].get("emailRoutingAdaptive") or []
        entries: list[EmailRoutingLogEntry] = []
        for row in raw_logs:
            if not isinstance(row, dict):
                continue
            entries.append(
                EmailRoutingLogEntry(
                    timestamp=str(row.get("datetime") or ""),
                    from_address=str(row.get("from") or ""),
                    to_address=str(row.get("to") or ""),
                    status=str(row.get("status") or ""),
                    action=str(row.get("action") or ""),
                    spf=str(row.get("spf") or ""),
                    dkim=str(row.get("dkim") or ""),
                    dmarc=str(row.get("dmarc") or ""),
                    error_detail=str(row.get("errorDetail") or ""),
                )
            )
        return entries


def _parse_rule(item: dict[str, Any]) -> RoutingRule:
    matchers = item.get("matchers") or []
    actions = item.get("actions") or []
    m0 = matchers[0] if matchers and isinstance(matchers[0], dict) else {}
    a0 = actions[0] if actions and isinstance(actions[0], dict) else {}
    val = a0.get("value")
    dests = [str(v) for v in val] if isinstance(val, list) else ([str(val)] if val else [])
    return RoutingRule(
        rule_id=str(item.get("id") or item.get("tag") or ""),
        name=str(item.get("name") or ""),
        enabled=bool(item.get("enabled", True)),
        priority=int(item.get("priority") or 0),
        match_type=str(m0.get("type") or "literal"),
        custom_address=str(m0.get("value") or ""),
        action_type=str(a0.get("type") or "forward"),
        destinations=dests,
    )


def _parse_catch_all(item: dict[str, Any]) -> CatchAllRule:
    actions = item.get("actions") or []
    a0 = actions[0] if actions and isinstance(actions[0], dict) else {}
    val = a0.get("value")
    dests = [str(v) for v in val] if isinstance(val, list) else ([str(val)] if val else [])
    return CatchAllRule(
        rule_id=str(item.get("id") or item.get("tag") or "catch_all"),
        name=str(item.get("name") or ""),
        enabled=bool(item.get("enabled", False)),
        action_type=str(a0.get("type") or "drop"),
        destinations=dests,
    )


def _extract_cf_errors(resp: httpx.Response, fallback: str) -> str:
    try:
        body = resp.json()
        errs = body.get("errors") or []
        msgs = [str(e.get("message") or "").strip() for e in errs if isinstance(e, dict) and e.get("message")]
        if msgs:
            return redact_secrets("; ".join(msgs))
    except Exception as exc:  # noqa: BLE001
        logger.debug("Could not parse Cloudflare error response JSON: %s", type(exc).__name__)
    return fallback
