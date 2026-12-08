"""Tests for real Payne2003/hanamedia Ed25519 Super Admin license, signing.key, and HANAREV1 live revocation."""

from __future__ import annotations

import json
import threading
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.auth.client import HanaMediaAuthClient
from app.auth.hanamedia_license import (
    HANA_LICENSE_PREFIX,
    HANA_REV_PREFIX,
    HANAMEDIA_DEFAULT_REVOCATION_URL,
    HANAMEDIA_TRUSTED_PUBLIC_KEYS,
    b64url_encode,
    build_trusted_key_map,
    key_id,
    verify_hana1_super_admin_license,
    verify_hanarev1,
    verify_super_admin_signing_key,
)
from app.auth.models import SensitiveAction
from app.core.exceptions import AuthenticationError, AuthorizationError, SessionRevokedError


def _sign_token(priv: Ed25519PrivateKey, payload: dict, prefix: str = HANA_LICENSE_PREFIX) -> str:
    body = b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    sig = priv.sign(f"{prefix}.{body}".encode("ascii"))
    return f"{prefix}.{body}.{b64url_encode(sig)}"


def _generate_keypair() -> tuple[Ed25519PrivateKey, bytes, str, str]:
    priv = Ed25519PrivateKey.generate()
    pub_raw = priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    pub_b64 = b64url_encode(pub_raw)
    return priv, pub_raw, pub_b64, key_id(pub_raw)


@pytest.mark.security
def test_pinned_hanamedia_root_key_and_default_revocation_url() -> None:
    trusted = build_trusted_key_map(HANAMEDIA_TRUSTED_PUBLIC_KEYS)
    assert "7e4f8d231675" in trusted
    assert HANAMEDIA_DEFAULT_REVOCATION_URL == (
        "https://raw.githubusercontent.com/Payne2003/hanamedia/license-revocations/revoked.txt"
    )


@pytest.mark.security
def test_ed25519_super_admin_license_and_revocation_enforcement(tmp_path: Path) -> None:
    priv, _pub_raw, pub_b64, kid = _generate_keypair()
    trusted = build_trusted_key_map((pub_b64,))
    future = (date.today() + timedelta(days=30)).isoformat()
    past = (date.today() - timedelta(days=1)).isoformat()

    # Valid HANAREV1 revocation document
    rev_doc = _sign_token(priv, {"kid": kid, "seq": 42, "ids": ["revoked-001"]}, prefix=HANA_REV_PREFIX)
    rev_payload = verify_hanarev1(rev_doc, trusted_keys=trusted)
    assert rev_payload["seq"] == 42
    assert "revoked-001" in rev_payload["ids"]

    # Valid SUPER_ADMIN HANA1 license passes
    sa_tok = _sign_token(
        priv,
        {"id": "sa-001", "kid": kid, "role": "super_admin", "name": "Hana Owner", "email": "owner@hanamedia.vn", "expires": future},
    )
    ok = verify_hana1_super_admin_license(sa_tok, revoked_ids={"revoked-001"}, trusted_keys=trusted)
    assert ok["id"] == "sa-001"

    # Non-super-admin roles strictly rejected
    for bad_role in ("admin", "manager", "leader", "staff", "user", "viewer", "guest"):
        bad_tok = _sign_token(
            priv, {"id": f"u-{bad_role}", "kid": kid, "role": bad_role, "expires": future}
        )
        with pytest.raises(AuthorizationError):
            verify_hana1_super_admin_license(bad_tok, revoked_ids=set(), trusted_keys=trusted)

    # Revoked license strictly rejected
    revoked_tok = _sign_token(
        priv, {"id": "revoked-001", "kid": kid, "role": "super_admin", "expires": future}
    )
    with pytest.raises(AuthorizationError, match="revoked"):
        verify_hana1_super_admin_license(revoked_tok, revoked_ids={"revoked-001"}, trusted_keys=trusted)

    # Expired license strictly rejected
    exp_tok = _sign_token(
        priv, {"id": "exp-001", "kid": kid, "role": "super_admin", "expires": past}
    )
    with pytest.raises(AuthenticationError, match="expired"):
        verify_hana1_super_admin_license(exp_tok, revoked_ids=set(), trusted_keys=trusted)

    # Tampered signature strictly rejected
    tampered = sa_tok[:-4] + "AAAA"
    with pytest.raises(AuthenticationError, match="signature"):
        verify_hana1_super_admin_license(tampered, revoked_ids=set(), trusted_keys=trusted)

    # Super Admin signing.key file verification
    key_file = tmp_path / "signing.key"
    key_file.write_bytes(
        priv.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    )
    verified_kid, verified_pub = verify_super_admin_signing_key(str(key_file), trusted_keys=trusted)
    assert verified_kid == kid
    assert verified_pub == pub_b64

    # Foreign signing.key rejected
    other_priv, _, _, _ = _generate_keypair()
    other_raw = other_priv.private_bytes(
        serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()
    )
    with pytest.raises(AuthorizationError):
        verify_super_admin_signing_key(other_raw, trusted_keys=trusted)


@pytest.mark.integration
@pytest.mark.security
async def test_hanamedia_license_client_live_revocation_check_and_mid_session_revoke() -> None:
    priv, _pub_raw, pub_b64, kid = _generate_keypair()
    future = (date.today() + timedelta(days=30)).isoformat()
    state = {"ids": []}

    class RevHandler(BaseHTTPRequestHandler):
        def log_message(self, _fmt, *_args):
            return

        def do_GET(self):  # noqa: N802
            doc = _sign_token(priv, {"kid": kid, "seq": 100, "ids": state["ids"]}, prefix=HANA_REV_PREFIX)
            raw = doc.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), RevHandler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        client = HanaMediaAuthClient(
            f"http://127.0.0.1:{httpd.server_port}/revoked.txt",
            provider="hanamedia_license",
            trusted_public_keys=(pub_b64,),
            allow_insecure_test_url=True,
        )
        sa_tok = _sign_token(
            priv,
            {"id": "sa-live-01", "kid": kid, "role": "super_admin", "name": "Owner", "email": "owner@hanamedia.vn", "expires": future},
        )
        session = await client.login("owner@hanamedia.vn", sa_tok)
        assert session.user.role == "SUPER_ADMIN"
        decision = await client.authorize_action(session, SensitiveAction.CLOUDFLARE_MANAGE)
        assert decision.allowed is True

        # Revoke mid-session on the server -> verify_session MUST raise SessionRevokedError!
        state["ids"].append("sa-live-01")
        with pytest.raises(SessionRevokedError, match="revoked"):
            await client.verify_session(session)
    finally:
        httpd.shutdown()
        httpd.server_close()
