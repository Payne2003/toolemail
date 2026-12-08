"""Integration and security tests for Cloudflare Email Manager (xaykenhyoutube.vn)."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from openpyxl import load_workbook

from app.core.exceptions import AuthenticationError, SessionRevokedError, ValidationError
from app.modules.cloudflare_email.client import CloudflareEmailClient
from app.modules.cloudflare_email.service import CloudflareEmailService


class LocalMockCloudflareServer:
    """Loopback mock implementing Cloudflare v4 Email Routing & GraphQL Analytics endpoints."""

    VALID_TOKEN = "cf_scoped_least_privilege_token_test_999"

    def __init__(self) -> None:
        self.destinations: dict[str, dict] = {
            "dest-1": {
                "id": "dest-1",
                "email": "inbox@hanamedia.vn",
                "verified": "2026-12-01T10:00:00Z",
                "created": "2026-12-01T09:55:00Z",
            }
        }
        self.rules: dict[str, dict] = {
            "rule-1": {
                "id": "rule-1",
                "name": "Forward contact@xaykenhyoutube.vn",
                "enabled": True,
                "priority": 0,
                "matchers": [{"type": "literal", "field": "to", "value": "contact@xaykenhyoutube.vn"}],
                "actions": [{"type": "forward", "value": ["inbox@hanamedia.vn"]}],
            }
        }
        self._seq = 10
        srv = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, _fmt, *_args):
                return

            def _send(self, code: int, payload: dict) -> None:
                raw = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _read_json(self) -> dict:
                n = int(self.headers.get("Content-Length") or 0)
                return json.loads(self.rfile.read(n).decode("utf-8")) if n > 0 else {}

            def _authed(self) -> bool:
                return self.headers.get("Authorization") == f"Bearer {srv.VALID_TOKEN}"

            def do_GET(self):  # noqa: N802
                if not self._authed():
                    return self._send(401, {"success": False, "errors": [{"message": "Invalid API Token"}]})
                parsed = urlparse(self.path)
                if parsed.path == "/user/tokens/verify":
                    return self._send(200, {"success": True, "result": {"id": "tok-1", "status": "active"}})
                if parsed.path == "/zones":
                    qs = parse_qs(parsed.query)
                    name = (qs.get("name") or [""])[0]
                    if name == "xaykenhyoutube.vn":
                        return self._send(
                            200,
                            {
                                "success": True,
                                "result": [
                                    {
                                        "id": "zone-xky-001",
                                        "name": "xaykenhyoutube.vn",
                                        "status": "active",
                                        "name_servers": ["ns1.cloudflare.com", "ns2.cloudflare.com"],
                                        "account": {"id": "acct-hana-001", "name": "HanaMedia CF"},
                                    }
                                ],
                            },
                        )
                    return self._send(200, {"success": True, "result": []})
                if parsed.path == "/zones/zone-xky-001/email/routing":
                    return self._send(
                        200,
                        {"success": True, "result": {"enabled": True, "status": "ready", "skip_wizard": True}},
                    )
                if parsed.path == "/zones/zone-xky-001/email/routing/dns":
                    return self._send(
                        200,
                        {
                            "success": True,
                            "result": [
                                {"type": "MX", "name": "xaykenhyoutube.vn", "content": "route1.mx.cloudflare.net", "priority": 29, "ttl": 1},
                                {"type": "TXT", "name": "xaykenhyoutube.vn", "content": "v=spf1 include:_spf.mx.cloudflare.net ~all", "ttl": 1},
                            ],
                        },
                    )
                if parsed.path == "/accounts/acct-hana-001/email/routing/addresses":
                    return self._send(200, {"success": True, "result": list(srv.destinations.values())})
                if parsed.path == "/zones/zone-xky-001/email/routing/rules":
                    return self._send(200, {"success": True, "result": list(srv.rules.values())})
                return self._send(404, {"success": False, "errors": [{"message": "Not found"}]})

            def do_POST(self):  # noqa: N802
                if not self._authed():
                    return self._send(401, {"success": False, "errors": [{"message": "Invalid API Token"}]})
                body = self._read_json()
                if self.path == "/accounts/acct-hana-001/email/routing/addresses":
                    srv._seq += 1
                    aid = f"dest-{srv._seq}"
                    rec = {"id": aid, "email": body["email"], "verified": "", "created": "2026-12-08T00:00:00Z"}
                    srv.destinations[aid] = rec
                    return self._send(200, {"success": True, "result": rec})
                if self.path == "/zones/zone-xky-001/email/routing/rules":
                    srv._seq += 1
                    rid = f"rule-{srv._seq}"
                    rec = {"id": rid, **body}
                    srv.rules[rid] = rec
                    return self._send(200, {"success": True, "result": rec})
                if self.path == "/graphql":
                    return self._send(
                        200,
                        {
                            "data": {
                                "viewer": {
                                    "zones": [
                                        {
                                            "emailRoutingAdaptive": [
                                                {
                                                    "datetime": "2026-12-08T02:00:00Z",
                                                    "from": "partner@client.com",
                                                    "to": "contact@xaykenhyoutube.vn",
                                                    "status": "delivered",
                                                    "action": "forward",
                                                    "spf": "pass",
                                                    "dkim": "pass",
                                                    "dmarc": "pass",
                                                    "errorDetail": "",
                                                }
                                            ]
                                        }
                                    ]
                                }
                            }
                        },
                    )
                return self._send(404, {"success": False, "errors": [{"message": "Not found"}]})

            def do_PUT(self):  # noqa: N802
                if not self._authed():
                    return self._send(401, {"success": False, "errors": [{"message": "Invalid API Token"}]})
                rid = self.path.rsplit("/", 1)[-1]
                body = self._read_json()
                rec = {"id": rid, **body}
                srv.rules[rid] = rec
                return self._send(200, {"success": True, "result": rec})

            def do_DELETE(self):  # noqa: N802
                if not self._authed():
                    return self._send(401, {"success": False, "errors": [{"message": "Invalid API Token"}]})
                target_id = self.path.rsplit("/", 1)[-1]
                srv.rules.pop(target_id, None)
                srv.destinations.pop(target_id, None)
                return self._send(200, {"success": True, "result": {"id": target_id}})

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._httpd.server_port}"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


@pytest.fixture()
def mock_cf_server():
    srv = LocalMockCloudflareServer()
    try:
        yield srv
    finally:
        srv.close()


@pytest.mark.integration
@pytest.mark.security
async def test_cloudflare_email_manager_full_lifecycle_and_security(
    authed_container, mock_cf_server, tmp_path: Path
) -> None:
    cf_client = CloudflareEmailClient(base_url=mock_cf_server.url, allow_insecure_test_url=True)
    svc = CloudflareEmailService(
        cf_client,
        authed_container.credentials,
        authed_container.auth_manager,
        authed_container.audit_service,
        default_domain="xaykenhyoutube.vn",
    )

    # Invalid token rejected
    with pytest.raises(AuthenticationError):
        await svc.save_api_token("wrong_token")

    # Valid scoped token verified & stored strictly in CredentialStore (never SQLite!)
    verify_res = await svc.save_api_token(mock_cf_server.VALID_TOKEN)
    assert verify_res.valid is True
    assert svc.has_token() is True
    assert mock_cf_server.VALID_TOKEN.encode() not in authed_container.settings.database_path.read_bytes()

    # Check xaykenhyoutube.vn status & DNS
    overview = await svc.get_domain_overview("xaykenhyoutube.vn")
    assert overview.domain == "xaykenhyoutube.vn"
    assert overview.zone_status == "active"
    assert overview.routing_enabled is True
    assert len(overview.dns_records) == 2

    # Manage destinations (list, add, delete)
    dests = await svc.list_destinations(overview.account_id)
    assert len(dests) == 1 and dests[0].verified is True
    added_dest = await svc.add_destination(overview.account_id, "team@hanamedia.vn")
    assert added_dest.status == "PENDING"
    assert await svc.delete_destination(overview.account_id, added_dest.address_id, added_dest.email)

    # Create forwarding email on xaykenhyoutube.vn (including formula payload in rule name to verify safe Excel export)
    created_rule = await svc.create_forwarding_address(
        zone_id=overview.zone_id,
        domain="xaykenhyoutube.vn",
        local_part="sales",
        destination_email="inbox@hanamedia.vn",
        rule_name="=CMD|' /C calc'!A0",
    )
    assert created_rule.custom_address == "sales@xaykenhyoutube.vn"

    # Reject mismatched domain
    with pytest.raises(ValidationError):
        await svc.create_forwarding_address(
            zone_id=overview.zone_id,
            domain="xaykenhyoutube.vn",
            local_part="bad@otherdomain.com",
            destination_email="inbox@hanamedia.vn",
        )

    # Toggle & list rules
    toggled = await svc.toggle_rule(overview.zone_id, created_rule, enabled=False)
    assert toggled.enabled is False
    all_rules = await svc.list_rules(overview.zone_id)
    assert len(all_rules) == 2

    # Check email routing logs
    logs = await svc.get_logs(overview.zone_id, hours=24)
    assert len(logs) == 1
    assert logs[0].to_address == "contact@xaykenhyoutube.vn"
    assert logs[0].spf == "pass"

    # Export to Excel & verify formula injection neutralized
    xlsx_path = await svc.export_to_excel(
        domain="xaykenhyoutube.vn",
        rules=all_rules,
        destinations=dests,
        output_dir=tmp_path / "cf_exports",
    )
    assert xlsx_path.is_file()
    wb = load_workbook(xlsx_path)
    assert "Forwarding Rules" in wb.sheetnames
    assert "Destination Addresses" in wb.sheetnames
    rows = list(wb["Forwarding Rules"].iter_rows(values_only=True))
    wb.close()
    sales_row = [r for r in rows[1:] if r[2] == "sales@xaykenhyoutube.vn"][0]
    assert str(sales_row[7]).startswith("'=CMD")

    # Delete rule & clear token
    assert await svc.delete_rule(overview.zone_id, created_rule.rule_id, created_rule.custom_address)
    await svc.clear_api_token()
    assert svc.has_token() is False


@pytest.mark.security
async def test_cloudflare_requires_super_admin_session(container, mock_cf_server) -> None:
    cf_client = CloudflareEmailClient(base_url=mock_cf_server.url, allow_insecure_test_url=True)
    svc = CloudflareEmailService(
        cf_client,
        container.credentials,
        container.auth_manager,
        container.audit_service,
    )
    with pytest.raises(SessionRevokedError):
        await svc.get_domain_overview("xaykenhyoutube.vn")
