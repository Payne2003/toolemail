"""Cryptographic verifier compatible with Payne2003/hanamedia Ed25519 Super Admin keys & live HANAREV1 revocations.

Real trusted root public key & live revocation channel sourced directly from:
  Payne2003/hanamedia -> runner/license_trust.py & runner/license.py
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from app.core.exceptions import AuthenticationError, AuthorizationError

# Real pinned Super Admin Ed25519 root public key from Payne2003/hanamedia/runner/license_trust.py
HANAMEDIA_TRUSTED_PUBLIC_KEYS: tuple[str, ...] = (
    "y0UGCTQNhS5ZBtpDaHAq0O_VOGwZF9eON4k7ba8m40s",
)

# Real live HTTPS revocation endpoint from Payne2003/hanamedia/runner/license_trust.py
HANAMEDIA_DEFAULT_REVOCATION_URL = (
    "https://raw.githubusercontent.com/Payne2003/hanamedia/license-revocations/revoked.txt"
)

HANA_LICENSE_PREFIX = "HANA1"
HANA_REV_PREFIX = "HANAREV1"


def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    cleaned = str(text or "").strip()
    return base64.urlsafe_b64decode(cleaned + "=" * (-len(cleaned) % 4))


def key_id(public_raw: bytes) -> str:
    return hashlib.sha256(public_raw).hexdigest()[:12]


def build_trusted_key_map(public_keys_b64: tuple[str, ...] = HANAMEDIA_TRUSTED_PUBLIC_KEYS) -> dict[str, bytes]:
    trusted: dict[str, bytes] = {}
    for item in public_keys_b64:
        raw = b64url_decode(item)
        if len(raw) == 32:
            trusted[key_id(raw)] = raw
    return trusted


def verify_hanarev1(
    revocation_text: str,
    trusted_keys: dict[str, bytes] | None = None,
) -> dict[str, Any]:
    """Verify a signed HANAREV1 revocation document against HanaMedia's pinned Super Admin root key."""
    trusted = trusted_keys if trusted_keys is not None else build_trusted_key_map()
    parts = re.sub(r"\s+", "", str(revocation_text or "")).split(".")
    if len(parts) != 3 or parts[0] != HANA_REV_PREFIX:
        raise AuthenticationError("Invalid HanaMedia HANAREV1 revocation format.")

    try:
        payload = json.loads(b64url_decode(parts[1]))
        signature = b64url_decode(parts[2])
    except Exception as exc:  # noqa: BLE001
        raise AuthenticationError("Corrupted HanaMedia revocation payload.") from exc

    if not isinstance(payload, dict):
        raise AuthenticationError("Invalid HanaMedia revocation payload object.")

    public = trusted.get(str(payload.get("kid") or ""))
    if not public:
        raise AuthenticationError("Revocation list was not signed by a trusted HanaMedia Super Admin key.")

    try:
        Ed25519PublicKey.from_public_bytes(public).verify(
            signature, f"{HANA_REV_PREFIX}.{parts[1]}".encode("ascii")
        )
    except InvalidSignature as exc:
        raise AuthenticationError("Invalid Ed25519 signature on HanaMedia revocation list.") from exc

    if not isinstance(payload.get("seq"), int) or not isinstance(payload.get("ids"), list):
        raise AuthenticationError("Malformed HanaMedia revocation payload fields.")

    return payload


def verify_hana1_super_admin_license(
    license_token: str,
    *,
    revoked_ids: set[str],
    trusted_keys: dict[str, bytes] | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Verify a HANA1 Ed25519 license key strictly requiring active SUPER_ADMIN role and non-revoked status."""
    trusted = trusted_keys if trusted_keys is not None else build_trusted_key_map()
    token = re.sub(r"\s+", "", str(license_token or ""))
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != HANA_LICENSE_PREFIX or len(token) > 40_000:
        raise AuthenticationError("Invalid HanaMedia license key format (expected HANA1.<payload>.<sig>).")

    try:
        payload = json.loads(b64url_decode(parts[1]))
        signature = b64url_decode(parts[2])
    except Exception as exc:  # noqa: BLE001
        raise AuthenticationError("Corrupted HanaMedia license key encoding.") from exc

    if not isinstance(payload, dict):
        raise AuthenticationError("Corrupted HanaMedia license payload.")

    # Only root-signed Super Admin keys are trusted (delegated sub-keys cannot hold Super Admin privilege)
    public = trusted.get(str(payload.get("kid") or ""))
    if not public:
        raise AuthorizationError("License key was not signed by HanaMedia root Super Admin key.")

    try:
        Ed25519PublicKey.from_public_bytes(public).verify(
            signature, f"{HANA_LICENSE_PREFIX}.{parts[1]}".encode("ascii")
        )
    except InvalidSignature as exc:
        raise AuthenticationError("Invalid Ed25519 signature on HanaMedia license key.") from exc

    expires_raw = str(payload.get("expires") or "").strip()
    try:
        expires_day = date.fromisoformat(expires_raw)
    except ValueError as exc:
        raise AuthenticationError("License key is missing a valid ISO expiration date.") from exc

    current_day = today or date.today()
    if expires_day < current_day:
        raise AuthenticationError(f"HanaMedia license key expired on {expires_day.isoformat()}.")

    lic_id = str(payload.get("id") or "").strip()
    if not lic_id:
        raise AuthenticationError("HanaMedia license key is missing a license ID.")

    chain_ids = {str(cid) for cid in (payload.get("chain_ids") or []) if cid}
    if lic_id in revoked_ids or bool(chain_ids & revoked_ids):
        raise AuthorizationError("HanaMedia license key has been revoked.")

    role = str(payload.get("role") or "").strip().lower()
    if role != "super_admin":
        raise AuthorizationError(
            f"Access denied: SUPER_ADMIN role required (license role is '{role or 'unknown'}')."
        )

    return payload


def verify_super_admin_signing_key(
    key_material: str | bytes,
    *,
    trusted_keys: dict[str, bytes] | None = None,
) -> tuple[str, str]:
    """Verify a HanaMedia Super Admin Ed25519 signing.key (file path, raw 32-byte, or base64/PEM).

    Returns (kid, public_b64) if and only if the private key corresponds to a pinned root TRUSTED_KEY.
    """
    trusted = trusted_keys if trusted_keys is not None else build_trusted_key_map()

    raw_bytes: bytes
    if isinstance(key_material, bytes):
        raw_bytes = key_material
    else:
        text = str(key_material or "").strip()
        if not text:
            raise AuthenticationError("Empty signing key material.")
        maybe_path = Path(text)
        raw_bytes = maybe_path.read_bytes() if maybe_path.is_file() else text.encode("utf-8")

    priv_key: Ed25519PrivateKey | None = None
    if len(raw_bytes) == 32:
        priv_key = Ed25519PrivateKey.from_private_bytes(raw_bytes)
    else:
        stripped = raw_bytes.strip()
        if stripped.startswith(b"-----BEGIN"):
            loaded = serialization.load_pem_private_key(stripped, password=None)
            if isinstance(loaded, Ed25519PrivateKey):
                priv_key = loaded
        else:
            try:
                decoded = b64url_decode(stripped.decode("ascii"))
                if len(decoded) == 32:
                    priv_key = Ed25519PrivateKey.from_private_bytes(decoded)
            except Exception as exc:  # noqa: BLE001
                raise AuthenticationError("Unrecognized HanaMedia signing.key format.") from exc

    if priv_key is None:
        raise AuthenticationError("Provided key is not a valid Ed25519 signing key.")

    pub_raw = priv_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    kid = key_id(pub_raw)
    if kid not in trusted or trusted[kid] != pub_raw:
        raise AuthorizationError(
            "Signing key does not match HanaMedia's pinned Super Admin root public key."
        )
    return kid, b64url_encode(pub_raw)
