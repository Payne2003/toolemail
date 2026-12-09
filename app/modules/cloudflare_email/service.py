"""CloudflareEmailService: Super-Admin-authorized Email Routing & Bulk Email Generation (Catch-all & API modes).

Strictly manages Cloudflare Email Routing (default domain: xaykenhyoutube.vn).
Stores least-privilege Cloudflare API Token ONLY in OS CredentialStore (never SQLite or logs).
Never creates Google or YouTube accounts automatically.
"""

from __future__ import annotations

import asyncio
import re
import secrets
import string
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from email_validator import EmailNotValidError, validate_email
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from app.auth.models import SensitiveAction
from app.auth.session_manager import AuthSessionManager
from app.core.exceptions import ValidationError
from app.core.logging_setup import redact_secrets
from app.models.cloudflare_email import BulkGenerationMode, CloudflareEmailRecord, NamingStyle
from app.modules.audit_logs.service import AuditService
from app.modules.cloudflare_email.client import CloudflareEmailClient
from app.modules.cloudflare_email.models import (
    BulkGenerateRequest,
    BulkGenerateResult,
    CatchAllRule,
    CloudflareDomainOverview,
    DestinationAddress,
    EmailRoutingLogEntry,
    RoutingRule,
    TokenVerifyResult,
)
from app.repositories.cloudflare_email_repo import CloudflareEmailRepository
from app.security.credential_store import CredentialStore
from app.security.sanitization import normalize_domain, sanitize_excel_cell, sanitize_filename

_LOCAL_PART_RE = re.compile(r"^[a-z0-9](?:[a-z0-9._+-]{0,62}[a-z0-9])?$")
_PREFIX_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,39}$")
_RANDOM_ALPHABET = string.ascii_lowercase + string.digits

MAX_CLOUDFLARE_RULES_PER_DOMAIN = 200


def generate_email_candidates(
    *,
    domain: str,
    prefix: str,
    count: int,
    naming_style: str = NamingStyle.SEQUENTIAL.value,
    start_index: int = 1,
    existing_emails: set[str] | None = None,
) -> tuple[list[str], int]:
    """Generate unique, normalized email candidates for a domain, skipping existing duplicates.

    - SEQUENTIAL: e.g. project001@xaykenhyoutube.vn .. project100@xaykenhyoutube.vn (zero-padded >= 3 digits)
    - RANDOM: e.g. project_a7k2m9@xaykenhyoutube.vn (cryptographically random via secrets)
    Returns (new_unique_emails, skipped_duplicates_count).
    """
    clean_domain = normalize_domain(domain)
    clean_prefix = str(prefix or "").strip().lower()
    if not _PREFIX_RE.match(clean_prefix):
        raise ValidationError(
            "Invalid prefix. Start with a letter/digit and use only lowercase letters, digits, '.', '_', '-' (max 40 chars)."
        )
    if count < 1 or count > 5000:
        raise ValidationError("Bulk count must be between 1 and 5000.")

    style = str(naming_style or NamingStyle.SEQUENTIAL.value).strip().upper()
    if style not in (NamingStyle.SEQUENTIAL.value, NamingStyle.RANDOM.value):
        raise ValidationError(f"Unsupported naming style: {naming_style}")

    known = {e.strip().lower() for e in (existing_emails or set())}
    generated: list[str] = []
    skipped = 0

    if style == NamingStyle.SEQUENTIAL.value:
        pad = max(3, len(str(start_index + count - 1)))
        idx = max(1, int(start_index))
        max_attempts = count + len(known) + 1000
        attempts = 0
        while len(generated) < count and attempts < max_attempts:
            attempts += 1
            candidate = f"{clean_prefix}{idx:0{pad}d}@{clean_domain}"
            idx += 1
            if candidate in known:
                skipped += 1
                continue
            known.add(candidate)
            generated.append(candidate)
    else:
        max_attempts = count * 20
        attempts = 0
        while len(generated) < count and attempts < max_attempts:
            attempts += 1
            suffix = "".join(secrets.choice(_RANDOM_ALPHABET) for _ in range(7))
            candidate = f"{clean_prefix}_{suffix}@{clean_domain}"
            if candidate in known:
                skipped += 1
                continue
            known.add(candidate)
            generated.append(candidate)

    return generated, skipped


class CloudflareEmailService:
    """High-level Cloudflare Email Routing & Bulk Email Generation service enforcing Super Admin RBAC."""

    VAULT_CREDENTIAL_KEY = "integration.cloudflare.vault_slot"
    DEFAULT_DOMAIN = "xaykenhyoutube.vn"

    def __init__(
        self,
        client: CloudflareEmailClient,
        credentials: CredentialStore,
        auth: AuthSessionManager,
        audit: AuditService,
        *,
        generated_repo: CloudflareEmailRepository | None = None,
        default_domain: str = DEFAULT_DOMAIN,
    ) -> None:
        self._client = client
        self._credentials = credentials
        self._auth = auth
        self._audit = audit
        self._generated_repo = generated_repo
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

    async def get_catch_all_status(self, zone_id: str) -> CatchAllRule:
        await self._auth.require_server_authorization(
            SensitiveAction.CLOUDFLARE_MANAGE, {"op": "get_catch_all", "zone_id": zone_id}
        )
        return await self._client.get_catch_all_rule(zone_id, self._get_token())

    async def configure_catch_all(
        self,
        zone_id: str,
        *,
        destination_email: str,
        enabled: bool = True,
    ) -> CatchAllRule:
        try:
            dest_norm = validate_email(destination_email.strip(), check_deliverability=False).normalized.lower()
        except EmailNotValidError as exc:
            raise ValidationError(f"Invalid destination email: {exc}") from exc

        await self._auth.require_server_authorization(
            SensitiveAction.CLOUDFLARE_MANAGE,
            {"op": "update_catch_all", "zone_id": zone_id, "destination": dest_norm, "enabled": enabled},
        )
        rule = await self._client.update_catch_all_rule(
            zone_id,
            destination_email=dest_norm,
            enabled=enabled,
            api_token=self._get_token(),
        )
        self._audit.log(
            "cloudflare.catch_all_update",
            resource=zone_id,
            details=f"Catch-all enabled={rule.enabled} -> {dest_norm}",
        )
        return rule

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
        """Create a single forwarding email address on the managed domain (e.g., contact@xaykenhyoutube.vn)."""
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

    def list_generated_emails(
        self,
        *,
        domain: str = "",
        mode: str = "",
        search: str = "",
    ) -> list[CloudflareEmailRecord]:
        if self._generated_repo is None:
            return []
        return self._generated_repo.list_records(domain=domain, mode=mode, search=search)

    async def delete_generated_emails(self, ids: list[int]) -> int:
        await self._auth.require_server_authorization(
            SensitiveAction.CLOUDFLARE_MANAGE, {"op": "delete_generated", "count": len(ids)}
        )
        if self._generated_repo is None or not ids:
            return 0
        deleted = self._generated_repo.delete_by_ids(ids)
        self._audit.log("cloudflare.bulk_delete", details=f"Deleted {deleted} generated email record(s)")
        return deleted

    async def bulk_generate_emails(
        self,
        req: BulkGenerateRequest,
        *,
        progress_cb: Callable[[int, int], None] | None = None,
    ) -> BulkGenerateResult:
        """Bulk-generate forwarding emails on a managed domain using either Catch-all or Cloudflare API mode.

        - CATCH_ALL: Enables/verifies Cloudflare Catch-all forwarding to `destination_email` (no per-rule 200 limit),
          generates deduplicated addresses, and persists them to SQLite.
        - CLOUDFLARE_API: Enforces Cloudflare's 200 rules/domain limit, deduplicates against both live rules
          and local DB, creates individual routing rules via API, and persists them with rule IDs.
        """
        clean_domain = normalize_domain(req.domain)
        mode = req.mode.strip().upper()
        if mode not in (BulkGenerationMode.CATCH_ALL.value, BulkGenerationMode.CLOUDFLARE_API.value):
            raise ValidationError(f"Unsupported bulk mode: {req.mode}")

        try:
            dest_norm = validate_email(req.destination_email.strip(), check_deliverability=False).normalized.lower()
        except EmailNotValidError as exc:
            raise ValidationError(f"Invalid destination email: {exc}") from exc

        await self._auth.require_server_authorization(
            SensitiveAction.CLOUDFLARE_MANAGE,
            {"op": "bulk_generate", "domain": clean_domain, "mode": mode, "count": req.count},
        )

        # Resolve zone_id automatically if not already provided
        zone_id = req.zone_id.strip()
        token = self._get_token()
        if not zone_id and (mode == BulkGenerationMode.CLOUDFLARE_API.value or req.auto_enable_catch_all):
            overview = await self._client.get_domain_overview(clean_domain, token)
            zone_id = overview.zone_id

        existing = (
            self._generated_repo.existing_emails_for_domain(clean_domain)
            if self._generated_repo is not None
            else set()
        )
        live_rule_emails: set[str] = set()
        existing_rule_count = 0

        if mode == BulkGenerationMode.CLOUDFLARE_API.value:
            live_rules = await self._client.list_routing_rules(zone_id, token)
            existing_rule_count = len(live_rules)
            live_rule_emails = {
                r.custom_address.strip().lower() for r in live_rules if r.custom_address
            }
            available_slots = MAX_CLOUDFLARE_RULES_PER_DOMAIN - existing_rule_count
            if available_slots <= 0:
                raise ValidationError(
                    f"Domain '{clean_domain}' already has {existing_rule_count}/{MAX_CLOUDFLARE_RULES_PER_DOMAIN} "
                    "Cloudflare Email Routing rules. Switch to Catch-all mode to generate unlimited addresses."
                )
            if req.count > available_slots:
                raise ValidationError(
                    f"Cloudflare API mode allows at most {MAX_CLOUDFLARE_RULES_PER_DOMAIN} rules/domain "
                    f"(currently {existing_rule_count}, remaining {available_slots}, requested {req.count}). "
                    "Reduce count or switch to Catch-all mode."
                )

        candidates, skipped_dups = generate_email_candidates(
            domain=clean_domain,
            prefix=req.prefix,
            count=req.count,
            naming_style=req.naming_style,
            start_index=req.start_index,
            existing_emails=existing | live_rule_emails,
        )

        catch_all_ok = False
        if mode == BulkGenerationMode.CATCH_ALL.value and req.auto_enable_catch_all and zone_id:
            ca = await self._client.update_catch_all_rule(
                zone_id,
                destination_email=dest_norm,
                enabled=True,
                api_token=token,
            )
            catch_all_ok = ca.enabled and dest_norm in [d.lower() for d in ca.destinations]

        actor = self._auth.current_user.email if self._auth.current_user else ""
        created_emails: list[str] = []
        errors: list[str] = []
        total = len(candidates)

        for idx, addr in enumerate(candidates, start=1):
            rule_id = ""
            status = "CATCH_ALL_ACTIVE" if mode == BulkGenerationMode.CATCH_ALL.value else "ACTIVE"
            if mode == BulkGenerationMode.CLOUDFLARE_API.value:
                try:
                    created_rule = await self._client.create_forwarding_rule(
                        zone_id,
                        custom_address=addr,
                        destination_email=dest_norm,
                        name=f"Bulk {addr}",
                        enabled=True,
                        api_token=token,
                    )
                    rule_id = created_rule.rule_id
                    if idx < total:
                        await asyncio.sleep(0.05)  # Polite Cloudflare API pacing
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"{addr}: {redact_secrets(str(exc))}")
                    if progress_cb:
                        progress_cb(idx, total)
                    continue

            if self._generated_repo is not None:
                _, inserted = self._generated_repo.insert_record(
                    email=addr,
                    domain=clean_domain,
                    prefix=req.prefix,
                    naming_style=req.naming_style.upper(),
                    mode=mode,
                    destination_email=dest_norm,
                    cloudflare_rule_id=rule_id,
                    status=status,
                    created_by=actor,
                )
                if not inserted:
                    skipped_dups += 1
                    if progress_cb:
                        progress_cb(idx, total)
                    continue

            created_emails.append(addr)
            if progress_cb and (idx % 10 == 0 or idx == total):
                progress_cb(idx, total)

        self._audit.log(
            "cloudflare.bulk_generate",
            resource=clean_domain,
            details=(
                f"mode={mode}, style={req.naming_style}, created={len(created_emails)}, "
                f"skipped={skipped_dups}, failed={len(errors)}, dest={dest_norm}"
            ),
        )
        return BulkGenerateResult(
            domain=clean_domain,
            mode=mode,
            naming_style=req.naming_style.upper(),
            destination_email=dest_norm,
            requested_count=req.count,
            created_count=len(created_emails),
            skipped_duplicates=skipped_dups,
            failed_count=len(errors),
            catch_all_configured=catch_all_ok,
            generated_emails=created_emails,
            errors=errors,
        )

    async def export_to_excel(
        self,
        *,
        domain: str,
        rules: list[RoutingRule],
        destinations: list[DestinationAddress],
        output_dir: Path,
        generated_records: list[CloudflareEmailRecord] | None = None,
    ) -> Path:
        """Export bulk-generated emails, Cloudflare forwarding rules, and destination addresses to styled .xlsx."""
        await self._auth.require_server_authorization(
            SensitiveAction.EXPORT_EXECUTE, {"source": "cloudflare_email", "domain": domain}
        )
        out_dir = Path(output_dir).expanduser().resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        safe_dom = sanitize_filename(domain.replace(".", "_"), "cloudflare")
        path = out_dir / f"cloudflare_emails_{safe_dom}_{stamp}.xlsx"

        gen_rows = (
            generated_records
            if generated_records is not None
            else self.list_generated_emails(domain=domain)
        )

        wb = Workbook()
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
        header_align = Alignment(horizontal="left", vertical="center")

        def _style_header(ws, headers: list[str], widths: list[int]) -> None:
            ws.append(headers)
            for c in range(1, len(headers) + 1):
                cell = ws.cell(row=1, column=c)
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = header_align
            ws.freeze_panes = "A2"
            for idx, width in enumerate(widths, start=1):
                ws.column_dimensions[ws.cell(row=1, column=idx).column_letter].width = width

        # Sheet 1: Forwarding Email Addresses & Routing Rules
        ws1 = wb.active
        assert ws1 is not None
        ws1.title = "Forwarding Rules"
        _style_header(
            ws1,
            ["Rule ID", "Domain", "Forwarding Email", "Action", "Destination(s)", "Enabled", "Priority", "Rule Name"],
            [26, 22, 34, 12, 34, 12, 10, 28],
        )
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

        # Sheet 2: Bulk Generated Emails (Catch-all & Cloudflare API)
        ws_bulk = wb.create_sheet("Generated Bulk Emails")
        _style_header(
            ws_bulk,
            ["ID", "Email", "Domain", "Mode", "Naming Style", "Destination Email", "Rule ID", "Status", "Created At"],
            [8, 36, 22, 18, 14, 34, 26, 18, 24],
        )
        for g in gen_rows:
            ws_bulk.append(
                [
                    str(g.id),
                    sanitize_excel_cell(g.email),
                    sanitize_excel_cell(g.domain),
                    sanitize_excel_cell(g.mode),
                    sanitize_excel_cell(g.naming_style),
                    sanitize_excel_cell(g.destination_email),
                    sanitize_excel_cell(g.cloudflare_rule_id or "-"),
                    sanitize_excel_cell(g.status),
                    g.created_at.isoformat() if g.created_at else "",
                ]
            )

        # Sheet 3: Destination Addresses
        ws2 = wb.create_sheet("Destination Addresses")
        _style_header(
            ws2,
            ["Address ID", "Destination Email", "Status", "Verified At", "Created At"],
            [26, 36, 14, 24, 24],
        )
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

        wb.save(path)
        wb.close()

        self._audit.log(
            "cloudflare.export_excel",
            resource=path.name,
            details=(
                f"Exported {len(gen_rows)} generated emails, {len(rules)} rules & "
                f"{len(destinations)} destinations for {domain}"
            ),
        )
        return path
