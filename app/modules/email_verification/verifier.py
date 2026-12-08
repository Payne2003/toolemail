"""Technical email verification engine (syntax, domain, DNS/MX, dedup, optional licensed provider API).

IMPORTANT DESIGN GUARANTEE:
- Clearly distinguishes technical domain/DNS/MX checks from true mailbox verification.
- NEVER treats MX AVAILABLE as proof that an individual mailbox exists.
- NEVER sends SMTP RCPT probes or unauthorized test emails.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field

import dns.exception
import dns.resolver
import httpx
from email_validator import EmailNotValidError, validate_email

from app.models.email_record import VerificationStatus
from app.modules.email_verification.disposable import is_disposable_domain, is_free_consumer_domain
from app.repositories.email_repo import EmailRepository
from app.security.credential_store import CredentialStore
from app.security.ssrf import tls_ssl_context

BUSINESS_ROLE_PREFIXES = frozenset({
    "info",
    "contact",
    "support",
    "sales",
    "business",
    "marketing",
    "office",
    "service",
    "services",
    "hello",
    "help",
    "admin",
    "press",
    "media",
    "partners",
    "partnerships",
    "billing",
    "careers",
    "hr",
    "legal",
    "compliance",
    "pr",
    "enquiries",
    "inquiries",
})


@dataclass
class EmailVerificationResult:
    raw_email: str
    normalized_email: str
    domain: str
    status: VerificationStatus
    is_business_email: bool
    is_disposable: bool
    mx_hosts: list[str] = field(default_factory=list)
    notes: str = ""


def _default_dns_lookup(domain: str, rdtype: str, timeout: float = 5.0) -> list[str]:
    resolver = dns.resolver.Resolver()
    resolver.lifetime = timeout
    resolver.timeout = min(3.0, timeout)
    answers = resolver.resolve(domain, rdtype)
    if rdtype == "MX":
        return [str(r.exchange).rstrip(".").lower() for r in answers]
    return [str(r) for r in answers]


class EmailVerifierService:
    """Performs syntax, normalization, dedup, business classification, DNS/MX, and optional licensed provider API checks."""

    PROVIDER_API_KEY_REF = "integration.email_verifier.api_key"

    def __init__(
        self,
        email_repo: EmailRepository,
        credentials: CredentialStore,
        *,
        provider_api_url: str = "",
        dns_lookup: Callable[[str, str, float], list[str]] | None = None,
        dns_timeout: float = 5.0,
    ) -> None:
        self._repo = email_repo
        self._credentials = credentials
        self.provider_api_url = provider_api_url.strip().rstrip("/")
        self._dns_lookup = dns_lookup or _default_dns_lookup
        self._dns_timeout = dns_timeout

    def set_provider_config(self, api_url: str, api_key: str | None = None) -> None:
        self.provider_api_url = str(api_url or "").strip().rstrip("/")
        if api_key is not None:
            if api_key.strip():
                self._credentials.set_secret(self.PROVIDER_API_KEY_REF, api_key.strip())
            else:
                self._credentials.delete_secret(self.PROVIDER_API_KEY_REF)

    async def verify_one(
        self,
        raw_email: str,
        *,
        seen_in_batch: set[str] | None = None,
        check_db_duplicate: bool = False,
        use_provider_api: bool = False,
    ) -> EmailVerificationResult:
        """Verify an email address strictly without sending probe emails."""
        raw = str(raw_email or "").strip()
        try:
            validated = validate_email(raw, check_deliverability=False)
            normalized = validated.normalized.lower()
            domain = validated.domain.lower()
            local_part = validated.local_part.lower()
        except EmailNotValidError as exc:
            return EmailVerificationResult(
                raw_email=raw,
                normalized_email=raw.lower(),
                domain="",
                status=VerificationStatus.INVALID,
                is_business_email=False,
                is_disposable=False,
                notes=f"Invalid email syntax: {exc}",
            )

        disposable = is_disposable_domain(domain)
        business = (not disposable) and (
            (not is_free_consumer_domain(domain)) or (local_part in BUSINESS_ROLE_PREFIXES)
        )

        # Duplicate detection (batch or DB)
        if seen_in_batch is not None:
            if normalized in seen_in_batch:
                return EmailVerificationResult(
                    raw_email=raw,
                    normalized_email=normalized,
                    domain=domain,
                    status=VerificationStatus.DUPLICATE,
                    is_business_email=business,
                    is_disposable=disposable,
                    notes="Duplicate email within current verification batch.",
                )
            seen_in_batch.add(normalized)

        if check_db_duplicate and self._repo.get_by_email(normalized) is not None:
            return EmailVerificationResult(
                raw_email=raw,
                normalized_email=normalized,
                domain=domain,
                status=VerificationStatus.DUPLICATE,
                is_business_email=business,
                is_disposable=disposable,
                notes="Email already exists in local database.",
            )

        if disposable:
            return EmailVerificationResult(
                raw_email=raw,
                normalized_email=normalized,
                domain=domain,
                status=VerificationStatus.INVALID,
                is_business_email=False,
                is_disposable=True,
                notes="Disposable/temporary email domain detected.",
            )

        # Optional licensed external provider verification (if configured & requested)
        if use_provider_api and self.provider_api_url:
            provider_result = await self._verify_via_provider(normalized, domain, business)
            if provider_result is not None:
                return provider_result

        # Technical DNS & MX verification (strictly non-intrusive)
        mx_hosts: list[str] = []
        has_domain_dns = False
        try:
            mx_hosts = await asyncio.to_thread(self._dns_lookup, domain, "MX", self._dns_timeout)
        except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN, dns.exception.DNSException, OSError):
            mx_hosts = []

        if mx_hosts:
            return EmailVerificationResult(
                raw_email=raw,
                normalized_email=normalized,
                domain=domain,
                status=VerificationStatus.MX_AVAILABLE,
                is_business_email=business,
                is_disposable=False,
                mx_hosts=mx_hosts,
                notes=(
                    f"Technical check: {len(mx_hosts)} MX record(s) found ({', '.join(mx_hosts[:3])}). "
                    "MX confirms domain mail routing only; mailbox existence is NOT guaranteed."
                ),
            )

        # Fallback: check A / AAAA DNS records to see if domain exists at all
        for rdtype in ("A", "AAAA"):
            try:
                addrs = await asyncio.to_thread(self._dns_lookup, domain, rdtype, self._dns_timeout)
                if addrs:
                    has_domain_dns = True
                    break
            except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN, dns.exception.DNSException, OSError):
                continue

        if has_domain_dns:
            return EmailVerificationResult(
                raw_email=raw,
                normalized_email=normalized,
                domain=domain,
                status=VerificationStatus.DOMAIN_VALID,
                is_business_email=business,
                is_disposable=False,
                notes="Domain resolves in DNS (A/AAAA), but no MX record was found.",
            )

        return EmailVerificationResult(
            raw_email=raw,
            normalized_email=normalized,
            domain=domain,
            status=VerificationStatus.SYNTAX_VALID,
            is_business_email=business,
            is_disposable=False,
            notes="Email syntax is valid, but domain DNS/MX records could not be resolved.",
        )

    async def _verify_via_provider(
        self,
        normalized: str,
        domain: str,
        business: bool,
    ) -> EmailVerificationResult | None:
        api_key = self._credentials.get_secret(self.PROVIDER_API_KEY_REF) or ""
        headers = {"Accept": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        try:
            async with httpx.AsyncClient(
                verify=tls_ssl_context(),
                timeout=httpx.Timeout(12.0),
                follow_redirects=False,
            ) as client:
                resp = await client.post(
                    self.provider_api_url,
                    json={"email": normalized},
                    headers=headers,
                )
                if resp.status_code != 200:
                    return None
                data = resp.json()
                verdict = str(data.get("status") or data.get("result") or "").strip().lower()
                if verdict in ("valid", "deliverable", "verified", "ok"):
                    return EmailVerificationResult(
                        raw_email=normalized,
                        normalized_email=normalized,
                        domain=domain,
                        status=VerificationStatus.VERIFIED_BY_PROVIDER,
                        is_business_email=business,
                        is_disposable=False,
                        notes=f"Verified by licensed provider API ({data.get('provider', 'configured')}).",
                    )
                if verdict in ("invalid", "undeliverable", "disposable"):
                    return EmailVerificationResult(
                        raw_email=normalized,
                        normalized_email=normalized,
                        domain=domain,
                        status=VerificationStatus.INVALID,
                        is_business_email=business,
                        is_disposable=verdict == "disposable",
                        notes=f"Marked invalid by licensed provider API ({verdict}).",
                    )
        except Exception:  # noqa: BLE001
            return None
        return None
