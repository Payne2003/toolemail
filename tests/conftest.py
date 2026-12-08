"""Shared pytest fixtures and real local HTTP test servers for integration, security, and GUI tests."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest

from app.config.settings import AppSettings
from app.services.container import ServiceContainer


class LocalMockAuthServer:
    """Real loopback HTTP server implementing the official HanaMedia Auth API & HanaPower Supabase contract."""

    def __init__(self) -> None:
        self.users: dict[str, dict[str, Any]] = {
            "superadmin@hanamedia.vn": {
                "user_id": "usr-sa-001",
                "email": "superadmin@hanamedia.vn",
                "password": "TestPassword!2026",
                "full_name": "HanaMedia Super Admin",
                "role": "SUPER_ADMIN",
                "roles": ["SUPER_ADMIN"],
                "is_active": True,
                "status": "ACTIVE",
            },
            "admin@hanamedia.vn": {
                "user_id": "usr-adm-002",
                "email": "admin@hanamedia.vn",
                "password": "TestPassword!2026",
                "full_name": "Standard Admin",
                "role": "ADMIN",
                "roles": ["ADMIN"],
                "is_active": True,
                "status": "ACTIVE",
            },
            "manager@hanamedia.vn": {
                "user_id": "usr-mgr-003",
                "email": "manager@hanamedia.vn",
                "password": "TestPassword!2026",
                "full_name": "Manager User",
                "role": "MANAGER",
                "roles": ["MANAGER"],
                "is_active": True,
                "status": "ACTIVE",
            },
            "leader@hanamedia.vn": {
                "user_id": "usr-ldr-004",
                "email": "leader@hanamedia.vn",
                "password": "TestPassword!2026",
                "full_name": "Leader User",
                "role": "LEADER",
                "roles": ["LEADER"],
                "is_active": True,
                "status": "ACTIVE",
            },
            "staff@hanamedia.vn": {
                "user_id": "usr-stf-005",
                "email": "staff@hanamedia.vn",
                "password": "TestPassword!2026",
                "full_name": "Staff User",
                "role": "STAFF",
                "roles": ["STAFF"],
                "is_active": True,
                "status": "ACTIVE",
            },
            "user@hanamedia.vn": {
                "user_id": "usr-usr-006",
                "email": "user@hanamedia.vn",
                "password": "TestPassword!2026",
                "full_name": "Basic User",
                "role": "USER",
                "roles": ["USER"],
                "is_active": True,
                "status": "ACTIVE",
            },
            "guest@hanamedia.vn": {
                "user_id": "usr-gst-007",
                "email": "guest@hanamedia.vn",
                "password": "TestPassword!2026",
                "full_name": "Guest User",
                "role": "GUEST",
                "roles": ["GUEST"],
                "is_active": True,
                "status": "ACTIVE",
            },
            "inactive@hanamedia.vn": {
                "user_id": "usr-ina-008",
                "email": "inactive@hanamedia.vn",
                "password": "TestPassword!2026",
                "full_name": "Inactive Super Admin",
                "role": "SUPER_ADMIN",
                "roles": ["SUPER_ADMIN"],
                "is_active": False,
                "status": "SUSPENDED",
            },
            "sysadmin@hanapower.vn": {
                "user_id": "usr-hp-009",
                "email": "sysadmin@hanapower.vn",
                "password": "TestPassword!2026",
                "full_name": "HanaPower SysAdmin",
                "role": "system_admin",
                "roles": ["system_admin"],
                "is_active": True,
                "status": "ACTIVE",
            },
        }
        self.tokens: dict[str, str] = {}
        self.revoked_tokens: set[str] = set()
        self.denied_actions: set[str] = set()
        self._counter = 0

        server_ref = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, _fmt, *_args):
                return

            def _send(self, code: int, body: dict) -> None:
                raw = json.dumps(body).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _read_json(self) -> dict:
                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0:
                    return {}
                return json.loads(self.rfile.read(length).decode("utf-8"))

            def _token_user(self) -> dict | None:
                auth = self.headers.get("Authorization") or ""
                if not auth.startswith("Bearer "):
                    return None
                tok = auth[7:].strip()
                if tok in server_ref.revoked_tokens:
                    return None
                email = server_ref.tokens.get(tok)
                return server_ref.users.get(email) if email else None

            def do_GET(self):  # noqa: N802
                if self.path == "/api/v1/auth/me":
                    user = self._token_user()
                    if not user:
                        return self._send(401, {"detail": "Token expired or revoked"})
                    return self._send(200, {"user": user})
                return self._send(404, {"detail": "Not found"})

            def do_POST(self):  # noqa: N802
                parsed = urlparse(self.path)
                body = self._read_json()

                if parsed.path == "/api/v1/auth/login":
                    email = str(body.get("email") or body.get("username") or "").lower()
                    pwd = str(body.get("password") or "")
                    user = server_ref.users.get(email)
                    if not user or user["password"] != pwd:
                        return self._send(401, {"detail": "Invalid email or password"})
                    server_ref._counter += 1
                    tok = f"hana_tok_{server_ref._counter}"
                    ref = f"hana_ref_{server_ref._counter}"
                    server_ref.tokens[tok] = email
                    server_ref.tokens[ref] = email
                    return self._send(200, {"access_token": tok, "refresh_token": ref, "expires_in": 900})

                if parsed.path == "/api/v1/auth/refresh":
                    ref = str(body.get("refresh_token") or "")
                    if ref in server_ref.revoked_tokens or ref not in server_ref.tokens:
                        return self._send(401, {"detail": "Refresh token revoked"})
                    email = server_ref.tokens[ref]
                    server_ref._counter += 1
                    new_tok = f"hana_tok_{server_ref._counter}"
                    server_ref.tokens[new_tok] = email
                    return self._send(200, {"access_token": new_tok, "refresh_token": ref, "expires_in": 900})

                if parsed.path == "/api/v1/auth/logout":
                    auth = self.headers.get("Authorization") or ""
                    if auth.startswith("Bearer "):
                        server_ref.revoked_tokens.add(auth[7:].strip())
                    return self._send(200, {"ok": True})

                if parsed.path == "/api/v1/auth/authorize":
                    user = self._token_user()
                    if not user:
                        return self._send(401, {"detail": "Unauthorized"})
                    if user["role"] != "SUPER_ADMIN" or not user["is_active"]:
                        return self._send(403, {"detail": "SUPER_ADMIN required"})
                    action = str(body.get("action") or "")
                    if action in server_ref.denied_actions:
                        return self._send(403, {"allowed": False, "reason": f"Policy denied {action}"})
                    return self._send(200, {"allowed": True, "reason": "ok", "policy_version": "1.0"})

                # HanaPower Supabase adapter endpoints
                if parsed.path == "/auth/v1/token":
                    qs = parse_qs(parsed.query)
                    grant = (qs.get("grant_type") or [""])[0]
                    if grant == "password":
                        email = str(body.get("email") or "").lower()
                        pwd = str(body.get("password") or "")
                        user = server_ref.users.get(email)
                        if not user or user["password"] != pwd:
                            return self._send(400, {"error_description": "Invalid login credentials"})
                        server_ref._counter += 1
                        tok = f"sb_tok_{server_ref._counter}"
                        ref = f"sb_ref_{server_ref._counter}"
                        server_ref.tokens[tok] = email
                        server_ref.tokens[ref] = email
                        return self._send(200, {"access_token": tok, "refresh_token": ref, "expires_in": 3600})
                    if grant == "refresh_token":
                        ref = str(body.get("refresh_token") or "")
                        if ref not in server_ref.tokens:
                            return self._send(401, {"error": "Invalid refresh token"})
                        email = server_ref.tokens[ref]
                        server_ref._counter += 1
                        tok = f"sb_tok_{server_ref._counter}"
                        server_ref.tokens[tok] = email
                        return self._send(200, {"access_token": tok, "refresh_token": ref, "expires_in": 3600})

                if parsed.path == "/rest/v1/rpc/get_my_context":
                    user = self._token_user()
                    if not user:
                        return self._send(401, {"message": "JWT invalid"})
                    return self._send(
                        200,
                        {
                            "user_id": user["user_id"],
                            "email": user["email"],
                            "full_name": user["full_name"],
                            "is_active": user["is_active"],
                            "roles": user["roles"],
                            "org_name": "HanaMedia",
                        },
                    )

                if parsed.path == "/auth/v1/logout":
                    return self._send(200, {})

                return self._send(404, {"detail": "Not found"})

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._httpd.server_port}"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def revoke_all(self) -> None:
        self.revoked_tokens.update(self.tokens.keys())

    def demote_super_admin(self) -> None:
        self.users["superadmin@hanamedia.vn"]["role"] = "STAFF"
        self.users["superadmin@hanamedia.vn"]["roles"] = ["STAFF"]

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


@pytest.fixture()
def mock_auth_server():
    srv = LocalMockAuthServer()
    try:
        yield srv
    finally:
        srv.close()


@pytest.fixture()
def container(tmp_path: Path, mock_auth_server: LocalMockAuthServer) -> ServiceContainer:
    settings = AppSettings(
        data_dir=str(tmp_path / "appdata"),
        auth_api_url=mock_auth_server.url,
        auth_provider="hanamedia_api",
        allow_insecure_test_auth_url=True,
    )
    c = ServiceContainer(settings=settings, memory_credentials=True, allow_loopback_for_tests=True)
    try:
        yield c
    finally:
        c.shutdown()


@pytest.fixture()
async def authed_container(container: ServiceContainer) -> ServiceContainer:
    await container.auth_manager.login("superadmin@hanamedia.vn", "TestPassword!2026")
    return container
