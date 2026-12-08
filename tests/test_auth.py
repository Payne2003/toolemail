"""Super Admin Authentication & Server-Side RBAC tests."""

from __future__ import annotations

import pytest

from app.auth.client import HanaMediaAuthClient
from app.auth.models import SensitiveAction
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConfigurationError,
    SessionRevokedError,
)


@pytest.mark.security
async def test_super_admin_login_succeeds(container) -> None:
    session = await container.auth_manager.login("superadmin@hanamedia.vn", "TestPassword!2026")
    assert session.user.email == "superadmin@hanamedia.vn"
    assert session.user.role == "SUPER_ADMIN"
    assert container.auth_manager.is_authenticated
    decision = await container.auth_manager.require_server_authorization(SensitiveAction.EXPORT_EXECUTE)
    assert decision.allowed is True


@pytest.mark.security
@pytest.mark.parametrize(
    "email",
    [
        "admin@hanamedia.vn",
        "manager@hanamedia.vn",
        "leader@hanamedia.vn",
        "staff@hanamedia.vn",
        "user@hanamedia.vn",
        "guest@hanamedia.vn",
        "inactive@hanamedia.vn",
    ],
)
async def test_non_super_admin_and_inactive_accounts_rejected(container, email: str) -> None:
    with pytest.raises(AuthorizationError):
        await container.auth_manager.login(email, "TestPassword!2026")
    assert not container.auth_manager.is_authenticated


@pytest.mark.security
async def test_wrong_password_rejected(container) -> None:
    with pytest.raises(AuthenticationError):
        await container.auth_manager.login("superadmin@hanamedia.vn", "WrongPassword")
    assert not container.auth_manager.is_authenticated


@pytest.mark.security
async def test_no_offline_bypass_and_https_enforced() -> None:
    unconfigured = HanaMediaAuthClient("", provider="hanamedia_api")
    with pytest.raises(ConfigurationError, match="offline authentication bypass is strictly disabled"):
        await unconfigured.login("superadmin@hanamedia.vn", "anything")

    plain_http = HanaMediaAuthClient("http://auth.hanamedia.vn", provider="hanamedia_api", allow_insecure_test_url=False)
    with pytest.raises(ConfigurationError, match="HTTPS"):
        await plain_http.login("superadmin@hanamedia.vn", "anything")

    plain_http_lic = HanaMediaAuthClient(
        "http://example.com/revoked.txt", provider="hanamedia_license", allow_insecure_test_url=False
    )
    with pytest.raises(ConfigurationError, match="HTTPS"):
        await plain_http_lic.login("", "HANA1.fake.sig")


@pytest.mark.security
async def test_token_refresh_and_logout_revocation(container, mock_auth_server) -> None:
    s1 = await container.auth_manager.login("superadmin@hanamedia.vn", "TestPassword!2026")
    old_token = s1.access_token
    refreshed = await container.auth_client.refresh_session(s1)
    assert refreshed.access_token != old_token
    assert refreshed.user.role == "SUPER_ADMIN"

    await container.auth_manager.logout()
    assert not container.auth_manager.is_authenticated


@pytest.mark.security
async def test_role_revocation_triggers_hook_and_locks_session(authed_container, mock_auth_server) -> None:
    hook_reasons: list[str] = []
    authed_container.auth_manager.register_revocation_hook(hook_reasons.append)

    # Backend demotes Super Admin to STAFF mid-session
    mock_auth_server.demote_super_admin()

    with pytest.raises(SessionRevokedError):
        await authed_container.auth_manager.verify_or_refresh()

    assert not authed_container.auth_manager.is_authenticated
    assert len(hook_reasons) == 1


@pytest.mark.security
async def test_server_side_action_policy_denial(authed_container, mock_auth_server) -> None:
    mock_auth_server.denied_actions.add(SensitiveAction.EXPORT_EXECUTE.value)
    with pytest.raises(AuthorizationError):
        await authed_container.auth_manager.require_server_authorization(SensitiveAction.EXPORT_EXECUTE)


@pytest.mark.security
async def test_hanapower_supabase_adapter_super_admin(mock_auth_server) -> None:
    client = HanaMediaAuthClient(
        mock_auth_server.url,
        provider="hanapower_supabase",
        supabase_anon_key="test-anon-key",
        allow_insecure_test_url=True,
    )
    session = await client.login("sysadmin@hanapower.vn", "TestPassword!2026")
    assert session.user.email == "sysadmin@hanapower.vn"
    assert session.user.is_super_admin(provider="hanapower_supabase")

    with pytest.raises(AuthorizationError):
        await client.login("staff@hanamedia.vn", "TestPassword!2026")
