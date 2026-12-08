"""Email Verification tests: syntax, normalization, dedup, disposable, DNS/MX technical check, provider API."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import dns.resolver
import httpx

from app.models.email_record import VerificationStatus
from app.modules.email_verification.verifier import EmailVerifierService
from app.security.credential_store import CredentialStore


async def test_email_verification_statuses_and_technical_distinction(container) -> None:
    def fake_dns(domain: str, rdtype: str, _timeout: float) -> list[str]:
        if domain == "hasmx.example.com" and rdtype == "MX":
            return ["mx1.hasmx.example.com", "mx2.hasmx.example.com"]
        if domain == "aonly.example.com" and rdtype == "A":
            return ["93.184.216.34"]
        raise dns.resolver.NXDOMAIN()

    verifier = EmailVerifierService(
        container.email_repo,
        CredentialStore(memory_only=True),
        dns_lookup=fake_dns,
    )
    seen: set[str] = set()

    # MX AVAILABLE — must explicitly state mailbox existence is NOT guaranteed
    r_mx = await verifier.verify_one("  INFO@HasMX.Example.com ", seen_in_batch=seen)
    assert r_mx.normalized_email == "info@hasmx.example.com"
    assert r_mx.status == VerificationStatus.MX_AVAILABLE
    assert r_mx.is_business_email is True
    assert "NOT guaranteed" in r_mx.notes

    # DUPLICATE in same batch
    r_dup = await verifier.verify_one("info@hasmx.example.com", seen_in_batch=seen)
    assert r_dup.status == VerificationStatus.DUPLICATE

    # DOMAIN VALID (A record only, no MX)
    r_dom = await verifier.verify_one("sales@aonly.example.com", seen_in_batch=seen)
    assert r_dom.status == VerificationStatus.DOMAIN_VALID

    # SYNTAX VALID (no DNS)
    r_syn = await verifier.verify_one("contact@nodns.invalidtld", seen_in_batch=seen)
    assert r_syn.status == VerificationStatus.SYNTAX_VALID

    # INVALID syntax
    r_inv = await verifier.verify_one("not-an-email@@bad", seen_in_batch=seen)
    assert r_inv.status == VerificationStatus.INVALID

    # Disposable email domain rejected
    r_disp = await verifier.verify_one("tempuser@mailinator.com", seen_in_batch=seen)
    assert r_disp.status == VerificationStatus.INVALID
    assert r_disp.is_disposable is True


async def test_email_verification_licensed_provider_api(container) -> None:
    verifier = EmailVerifierService(
        container.email_repo,
        CredentialStore(memory_only=True),
        provider_api_url="https://verifier.example.com/v1/check",
        dns_lookup=lambda *_args: [],
    )
    ok_resp = httpx.Response(200, json={"status": "deliverable", "provider": "LicensedVerifier"})
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=ok_resp)):
        res = await verifier.verify_one("contact@acme.com", use_provider_api=True)
    assert res.status == VerificationStatus.VERIFIED_BY_PROVIDER
    assert "LicensedVerifier" in res.notes
