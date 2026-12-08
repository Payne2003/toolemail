"""CloudflareEmailService: Super-Admin-authorized Email Routing management & formula-safe Excel export.

Strictly manages Cloudflare Email Routing (default domain: xaykenhyoutube.vn).
Stores least-privilege Cloudflare API Token ONLY in OS CredentialStore (never SQLite or logs).
Never creates Google or YouTube accounts automatically.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from email_validator import EmailNotValidError, validate_email
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from app.auth.models import SensitiveAction
from app.auth.session_manager import AuthSessionManager
from app.core.exceptions import ValidationError
from app.modules.audit_logs.service import AuditService
from app.modules.cloudflare_email.client import CloudflareEmailClient
from app.modules.cloudflare_email.models import (
    CloudflareDomainOverview,
    DestinationAddress,
    EmailRoutingLogEntry,
    RoutingRule,
    TokenVerifyResult,
)
from app.security.credential_store import CredentialStore
from app.security.sanitization import normalize_domain, sanitize_excel_cell, sanitize_filename

_LOCAL_PART_RE = re.compile(r"^[a-z0-9](?:[a-z0-9._+-]{0,62}[a-z0-9])?$")


class CloudflareEmailService:
    """High-level Cloudflare Email Routing service enforcing Super Admin RBAC, keyring token vault, and audit logs."""

    VAULT_CREDENTIAL_KEY = "integration.cloudflare.vault_slot"
    DEFAULT_DOMAIN = "xaykenhyoutube.vn"

    def __init__(
        self,
        client: CloudflareEmailClient,
        credentials: CredentialStore,
        auth: AuthSessionManager,
        audit: AuditService,
        *,
        default_domain: str = DEFAULT_DOMAIN,
    ) -> None:
        self._client = client
        self._credentials = credentials
        self._auth = auth
        self._audit = audit
        self.default_domain = default_domain.strip().lower() or self.DEFAULT_DOMAIN

    def has_token(self) -> bool:
        return bool(self._credentials.get_secret(self.VAULT_CREDENTIAL_KEY))

    def _get_token(self) -> str:
        return (self._credentials.get_secret(self.VAULT_CREDENTIAL_KEY) or "").strip()

    async def save_api_token(self, api_token: str) -> TokenVerifyResult:
        await self._auth.require_server_authorization(
            SensitiveAction.CLOUDFLARE_MANAGE, {"op": "save_token"}
        )
        cleaned = str(api_token or "").strip()
        if not cleaned:
            raise ValidationError("Cloudflare API Token must not be empty.")
        result = await self._client.verify_token(cleaned)
        if not result.valid:
            self._audit.log("cloudflare.token_verify", status="FAILED", details=result.message)
            raise ValidationError(f"Cloudflare API Token is not active ({result.status}).")
        self._credentials.set_secret(self.VAULT_CREDENTIAL_KEY, cleaned)
        self._audit.log("cloudflare.token_save", status="SUCCESS", details="Least-privilege API Token stored in OS vault")
        return result

    async def clear_api_token(self) -> None:
        await self._auth.require_server_authorization(
            SensitiveAction.CLOUDFLARE_MANAGE, {"op": "clear_token"}
        )
        self._credentials.delete_secret(self.VAULT_CREDENTIAL_KEY)
        self._audit.log("cloudflare.token_clear", status="SUCCESS", details="Cloudflare API Token wiped from OS vault")

    async def verify_stored_token(self) -> TokenVerifyResult:
        await self._auth.require_server_authorization(
            SensitiveAction.CLOUDFLARE_MANAGE, {"op": "verify_token"}
        )
        return await self._client.verify_token(self._get_token())

    async def get_domain_overview(self, domain: str | None = None) -> CloudflareDomainOverview:
        target = normalize_domain(domain or self.default_domain)
        await self._auth.require_server_authorization(
            SensitiveAction.CLOUDFLARE_MANAGE, {"op": "domain_overview", "domain": target}
        )
        overview = await self._client.get_domain_overview(target, self._get_token())
        self._audit.log(
            "cloudflare.domain_check",
            resource=target,
            details=f"zone={overview.zone_status}, routing={overview.routing_status}",
        )
        return overview

    async def list_destinations(self, account_id: str) -> list[DestinationAddress]:
        await self._auth.require_server_authorization(
            SensitiveAction.CLOUDFLARE_MANAGE, {"op": "list_destinations"}
        )
        return await self._client.list_destination_addresses(account_id, self._get_token())

    async def add_destination(self, account_id: str, email: str) -> DestinationAddress:
        try:
            validated = validate_email(email.strip(), check_deliverability=False)
            clean_email = validated.normalized.lower()
        except EmailNotValidError as exc:
            raise ValidationError(f"Invalid destination email: {exc}") from exc

        await self._auth.require_server_authorization(
            SensitiveAction.CLOUDFLARE_MANAGE, {"op": "add_destination", "email": clean_email}
        )
        dest = await self._client.create_destination_address(account_id, clean_email, self._get_token())
        self._audit.log("cloudflare.destination_add", resource=clean_email, details=f"status={dest.status}")
        return dest

    async def delete_destination(self, account_id: str, address_id: str, email_label: str = "") -> bool:
        await self._auth.require_server_authorization(
            SensitiveAction.CLOUDFLARE_MANAGE, {"op": "delete_destination", "address_id": address_id}
        )
        ok = await self._client.delete_destination_address(account_id, address_id, self._get_token())
        self._audit.log("cloudflare.destination_delete", resource=email_label or address_id)
        return ok

    async def list_rules(self, zone_id: str) -> list[RoutingRule]:
        await self._auth.require_server_authorization(
            SensitiveAction.CLOUDFLARE_MANAGE, {"op": "list_rules", "zone_id": zone_id}
        )
        return await self._client.list_routing_rules(zone_id, self._get_token())

    async def create_forwarding_address(
        self,
        *,
        zone_id: str,
        domain: str,
        local_part: str,
        destination_email: str,
        rule_name: str = "",
        enabled: bool = True,
    ) -> RoutingRule:
        """Create a forwarding email address on the managed domain (e.g., contact@xaykenhyoutube.vn)."""
        clean_domain = normalize_domain(domain)
        prefix = str(local_part or "").strip().lower()
        if "@" in prefix:
            prefix, supplied_dom = prefix.split("@", 1)
            if normalize_domain(supplied_dom) != clean_domain:
                raise ValidationError(f"Custom email must belong to domain '{clean_domain}'.")
        if not _LOCAL_PART_RE.match(prefix):
            raise ValidationError(f"Invalid email prefix '{local_part}'. Use letters, digits, ., _, +, -.")

        try:
            dest_norm = validate_email(destination_email.strip(), check_deliverability=False).normalized.lower()
        except EmailNotValidError as exc:
            raise ValidationError(f"Invalid destination email: {exc}") from exc

        custom_email = f"{prefix}@{clean_domain}"
        await self._auth.require_server_authorization(
            SensitiveAction.CLOUDFLARE_MANAGE,
            {"op": "create_forwarding", "custom_address": custom_email, "destination": dest_norm},
        )
        rule = await self._client.create_forwarding_rule(
            zone_id,
            custom_address=custom_email,
            destination_email=dest_norm,
            name=rule_name or f"Forward {custom_email}",
            enabled=enabled,
            api_token=self._get_token(),
        )
        self._audit.log(
            "cloudflare.rule_create",
            resource=custom_email,
            details=f"Forward -> {dest_norm} (enabled={enabled})",
        )
        return rule

    async def toggle_rule(self, zone_id: str, rule: RoutingRule, enabled: bool) -> RoutingRule:
        await self._auth.require_server_authorization(
            SensitiveAction.CLOUDFLARE_MANAGE,
            {"op": "toggle_rule", "rule_id": rule.rule_id, "enabled": enabled},
        )
        updated = await self._client.update_routing_rule(zone_id, rule, enabled=enabled, api_token=self._get_token())
        self._audit.log(
            "cloudflare.rule_update",
            resource=rule.custom_address or rule.rule_id,
            details=f"enabled={enabled}",
        )
        return updated

    async def delete_rule(self, zone_id: str, rule_id: str, label: str = "") -> bool:
        await self._auth.require_server_authorization(
            SensitiveAction.CLOUDFLARE_MANAGE, {"op": "delete_rule", "rule_id": rule_id}
        )
        ok = await self._client.delete_routing_rule(zone_id, rule_id, self._get_token())
        self._audit.log("cloudflare.rule_delete", resource=label or rule_id)
        return ok

    async def get_logs(self, zone_id: str, *, hours: int = 24, limit: int = 100) -> list[EmailRoutingLogEntry]:
        await self._auth.require_server_authorization(
            SensitiveAction.CLOUDFLARE_MANAGE, {"op": "get_logs", "zone_id": zone_id}
        )
        return await self._client.get_email_logs(zone_id, self._get_token(), hours=hours, limit=limit)

    async def export_to_excel(
        self,
        *,
        domain: str,
        rules: list[RoutingRule],
        destinations: list[DestinationAddress],
        output_dir: Path,
    ) -> Path:
        """Export Cloudflare forwarding emails, routing rules, and destination addresses to styled .xlsx."""
        await self._auth.require_server_authorization(
            SensitiveAction.EXPORT_EXECUTE, {"source": "cloudflare_email", "domain": domain}
        )
        out_dir = Path(output_dir).expanduser().resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        safe_dom = sanitize_filename(domain.replace(".", "_"), "cloudflare")
        path = out_dir / f"cloudflare_emails_{safe_dom}_{stamp}.xlsx"

        wb = Workbook()
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
        header_align = Alignment(horizontal="left", vertical="center")

        # Sheet 1: Forwarding Email Addresses & Routing Rules
        ws1 = wb.active
        assert ws1 is not None
        ws1.title = "Forwarding Rules"
        h1 = ["Rule ID", "Domain", "Forwarding Email", "Action", "Destination(s)", "Enabled", "Priority", "Rule Name"]
        ws1.append(h1)
        for c in range(1, len(h1) + 1):
            cell = ws1.cell(row=1, column=c)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_align
        ws1.freeze_panes = "A2"

        for r in rules:
            ws1.append(
                [
                    sanitize_excel_cell(r.rule_id),
                    sanitize_excel_cell(domain),
                    sanitize_excel_cell(r.custom_address),
                    sanitize_excel_cell(r.action_type),
                    sanitize_excel_cell(", ".join(r.destinations)),
                    "ENABLED" if r.enabled else "DISABLED",
                    str(r.priority),
                    sanitize_excel_cell(r.name),
                ]
            )
        for idx, width in enumerate([26, 22, 34, 12, 34, 12, 10, 28], start=1):
            ws1.column_dimensions[ws1.cell(row=1, column=idx).column_letter].width = width

        # Sheet 2: Destination Addresses
        ws2 = wb.create_sheet("Destination Addresses")
        h2 = ["Address ID", "Destination Email", "Status", "Verified At", "Created At"]
        ws2.append(h2)
        for c in range(1, len(h2) + 1):
            cell = ws2.cell(row=1, column=c)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_align
        ws2.freeze_panes = "A2"

        for d in destinations:
            ws2.append(
                [
                    sanitize_excel_cell(d.address_id),
                    sanitize_excel_cell(d.email),
                    sanitize_excel_cell(d.status),
                    sanitize_excel_cell(d.verified_at),
                    sanitize_excel_cell(d.created_at),
                ]
            )
        for idx, width in enumerate([26, 36, 14, 24, 24], start=1):
            ws2.column_dimensions[ws2.cell(row=1, column=idx).column_letter].width = width

        wb.save(path)
        wb.close()

        self._audit.log(
            "cloudflare.export_excel",
            resource=path.name,
            details=f"Exported {len(rules)} rules & {len(destinations)} destinations for {domain}",
        )
        return path
