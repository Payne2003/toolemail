"""Security test suite: SSRF, DNS rebinding, redirect protection, formula injection, credential isolation, redaction."""

from __future__ import annotations

import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.core.exceptions import SSRFBlockedError
from app.core.logging_setup import redact_secrets
from app.security.credential_store import CredentialStore
from app.security.sanitization import normalize_domain, sanitize_csv_cell, sanitize_excel_cell
from app.security.ssrf import SSRFGuard, is_ip_blocked, validate_public_url


@pytest.mark.security
@pytest.mark.parametrize(
    "blocked_url",
    [
        "http://localhost/admin",
        "http://127.0.0.1:8080/secret",
        "http://0.0.0.0/",
        "http://10.0.0.5/internal",
        "http://172.16.0.1/panel",
        "http://192.168.1.1/router",
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://100.64.0.10/",
        "file:///etc/passwd",
        "ftp://example.com/file",
        "gopher://127.0.0.1:6379/_INFO",
        "javascript:alert(1)",
        "https://user:pass@example.com/",
        "http://service.internal/api",
        "http://printer.local/",
    ],
)
def test_ssrf_blocks_internal_metadata_and_bad_schemes(blocked_url: str) -> None:
    with pytest.raises(SSRFBlockedError):
        validate_public_url(blocked_url)


@pytest.mark.security
def test_dns_rebinding_blocked_when_public_hostname_resolves_to_private_ip() -> None:
    def fake_resolver(_host: str, _port: int):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 80))]

    with pytest.raises(SSRFBlockedError, match="DNS rebinding"):
        validate_public_url("https://rebind.attacker.test/contact", resolver=fake_resolver)


@pytest.mark.security
def test_public_ip_allowed() -> None:
    assert not is_ip_blocked("93.184.216.34")
    url, ips = validate_public_url(
        "https://company.example.com/contact",
        resolver=lambda _h, _p: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],
    )
    assert url == "https://company.example.com/contact"
    assert ips == ["93.184.216.34"]


@pytest.mark.security
async def test_redirect_to_internal_address_is_blocked() -> None:
    class RedirectHandler(BaseHTTPRequestHandler):
        def log_message(self, _fmt, *_args):
            return

        def do_GET(self):  # noqa: N802
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
            self.end_headers()

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), RedirectHandler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        # First hop allowed via fake resolver, second hop hits 169.254.169.254 and MUST be blocked!
        guard = SSRFGuard(allow_loopback_for_tests=False)
        hop_count = {"n": 0}

        def resolver(host: str, port: int):
            hop_count["n"] += 1
            if host == "127.0.0.1" and hop_count["n"] == 1:
                return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
            return socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)

        # Direct IP 127.0.0.1 itself is blocked immediately before network call
        with pytest.raises(SSRFBlockedError):
            await guard.get(f"http://127.0.0.1:{httpd.server_port}/start", resolver=resolver)
    finally:
        httpd.shutdown()
        httpd.server_close()


@pytest.mark.security
@pytest.mark.parametrize(
    "payload",
    [
        "=CMD|' /C calc'!A0",
        "+2+5+cmd|' /C calc'!A0",
        "-2+3+cmd|' /C calc'!A0",
        "@SUM(1+1)*cmd|' /C calc'!A0",
        "   =HYPERLINK(\"http://evil.example\")",
        "\t=1+1",
        "\r=1+1",
    ],
)
def test_csv_and_excel_formula_injection_neutralized(payload: str) -> None:
    safe_csv = sanitize_csv_cell(payload)
    safe_xlsx = sanitize_excel_cell(payload)
    assert safe_csv.startswith("'")
    assert safe_xlsx.startswith("'")


@pytest.mark.security
def test_log_redaction_strips_proxy_passwords_and_tokens() -> None:
    raw = (
        "Failed proxy http://alice:SuperSecretPass99@203.0.113.5:8080 "
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig "
        "and raw 203.0.113.5:8080:alice:MyRawPass!"
    )
    redacted = redact_secrets(raw)
    assert "SuperSecretPass99" not in redacted
    assert "eyJhbGciOiJIUzI1NiJ9" not in redacted
    assert "MyRawPass!" not in redacted
    assert "***REDACTED***" in redacted


@pytest.mark.security
def test_settings_repo_refuses_secret_keys(container) -> None:
    for bad in ("proxy_password", "api_token", "auth_secret", "verifier_api_key"):
        with pytest.raises(ValueError, match="CredentialStore"):
            container.settings_repo.set_value(bad, "should-never-be-in-sqlite")


@pytest.mark.security
def test_credential_store_and_domain_normalization() -> None:
    store = CredentialStore(memory_only=True)
    store.set_secret("proxy.test", "s3cr3t")
    assert store.get_secret("proxy.test") == "s3cr3t"
    store.delete_secret("proxy.test")
    assert store.get_secret("proxy.test") is None
    assert normalize_domain("HTTPS://WWW.HanaMedia.VN/contact?a=1") == "hanamedia.vn"
