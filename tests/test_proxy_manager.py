"""Proxy Manager tests: parsing, keyring password isolation, health states, and strict fail-closed US proxy policy."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.core.exceptions import ProxyRequiredError
from app.models.proxy import ProxyStatus
from app.modules.proxy_manager.parser import parse_proxy_file, parse_proxy_line


def test_parse_proxy_formats_including_colon_in_password(tmp_path: Path) -> None:
    p1 = parse_proxy_line("socks5://alice:p%40ss@203.0.113.10:1080")
    assert p1.scheme == "socks5"
    assert p1.host == "203.0.113.10"
    assert p1.port == 1080
    assert p1.username == "alice"
    assert p1.password == "p@ss"

    p2 = parse_proxy_line("203.0.113.20:8080:bob:sec:ret:pass")
    assert p2.scheme == "http"
    assert p2.username == "bob"
    assert p2.password == "sec:ret:pass"

    csv_file = tmp_path / "proxies.csv"
    csv_file.write_text(
        "scheme,host,port,username,password,country\nhttps,203.0.113.30,8443,usr,pwd,US\n",
        encoding="utf-8",
    )
    imported = parse_proxy_file(csv_file)
    assert len(imported) == 1
    assert imported[0].scheme == "https"
    assert imported[0].country_code == "US"


@pytest.mark.security
async def test_proxy_password_never_stored_in_sqlite_and_masked_in_endpoint(authed_container) -> None:
    rec = await authed_container.proxy_manager.add_proxy(
        scheme="http",
        host="203.0.113.44",
        port=8080,
        username="hana_user",
        password="UltraSecretProxyPassword99!",
        label="US Static #1",
        country_code="US",
    )
    assert rec.credential_key != ""
    assert "UltraSecretProxyPassword99!" not in authed_container.proxy_repo.masked_endpoint(rec)
    # Inspect raw SQLite database bytes to guarantee password is NOT stored in DB
    db_bytes = authed_container.settings.database_path.read_bytes()
    assert b"UltraSecretProxyPassword99!" not in db_bytes
    # Runtime URL resolves securely from CredentialStore
    full_url = authed_container.proxy_repo.build_proxy_url(rec)
    assert "UltraSecretProxyPassword99%21" in full_url


@pytest.mark.security
async def test_fail_closed_us_proxy_never_falls_back_to_real_ip(authed_container) -> None:
    # No ONLINE US proxy exists -> MUST raise ProxyRequiredError instead of returning None!
    with pytest.raises(ProxyRequiredError, match="prevent real-IP leak"):
        authed_container.proxy_manager.resolve_proxy_for_task(require_proxy=True, required_country="US")

    # Add an OFFLINE US proxy -> STILL MUST FAIL CLOSED!
    p = await authed_container.proxy_manager.add_proxy(
        scheme="http", host="203.0.113.50", port=8080, country_code="US", enabled=True
    )
    authed_container.proxy_repo.update_health(p.id, status=ProxyStatus.OFFLINE.value)
    with pytest.raises(ProxyRequiredError):
        authed_container.proxy_manager.resolve_proxy_for_task(require_proxy=True, required_country="US")

    # Mark ONLINE -> now resolves cleanly
    authed_container.proxy_repo.update_health(
        p.id, status=ProxyStatus.ONLINE.value, country_code="US", external_ip="203.0.113.50", latency_ms=42.0
    )
    resolved_rec, proxy_url = authed_container.proxy_manager.resolve_proxy_for_task(
        require_proxy=True, required_country="US"
    )
    assert resolved_rec is not None and resolved_rec.id == p.id
    assert proxy_url == "http://203.0.113.50:8080"


async def test_proxy_health_check_states(authed_container) -> None:
    p = await authed_container.proxy_manager.add_proxy(scheme="http", host="203.0.113.99", port=8080)

    # 1. ONLINE with full geo
    ok_resp = httpx.Response(
        200,
        json={"ip": "203.0.113.99", "country_code": "US", "country": "United States", "region": "Texas", "city": "Austin"},
    )
    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=ok_resp)):
        r1 = await authed_container.proxy_manager.check_proxy(p.id, require_auth=False)
        assert r1.status == ProxyStatus.ONLINE
        assert r1.country_code == "US"
        assert r1.city == "Austin"

    # 2. AUTH FAILED (407)
    auth_resp = httpx.Response(407)
    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=auth_resp)):
        r2 = await authed_container.proxy_manager.check_proxy(p.id, require_auth=False)
        assert r2.status == ProxyStatus.AUTH_FAILED

    # 3. UNKNOWN LOCATION
    unk_resp = httpx.Response(200, json={"ip": "203.0.113.99"})
    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=unk_resp)):
        r3 = await authed_container.proxy_manager.check_proxy(p.id, require_auth=False)
        assert r3.status == ProxyStatus.UNKNOWN_LOCATION

    # 4. TIMEOUT
    with patch("httpx.AsyncClient.get", new=AsyncMock(side_effect=httpx.ReadTimeout("timeout"))):
        r4 = await authed_container.proxy_manager.check_proxy(p.id, require_auth=False)
        assert r4.status == ProxyStatus.TIMEOUT

    # 5. OFFLINE
    with patch("httpx.AsyncClient.get", new=AsyncMock(side_effect=httpx.ConnectError("refused"))):
        r5 = await authed_container.proxy_manager.check_proxy(p.id, require_auth=False)
        assert r5.status == ProxyStatus.OFFLINE
