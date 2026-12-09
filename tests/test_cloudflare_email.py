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
        self.catch_all: dict = {
            "id": "catch-all-1",
            "name": "Default Catch-All",
            "enabled": False,
            "matchers": [{"type": "all"}],
            "actions": [{"type": "drop", "value": []}],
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
                if parsed.path == "/zones/zone-xky-001/email/routing/rules/catch_all":
                    return self._send(200, {"success": True, "result": srv.catch_all})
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
                body = self._read_json()
                if self.path == "/zones/zone-xky-001/email/routing/rules/catch_all":
                    srv.catch_all = {"id": "catch-all-1", **body}
                    return self._send(200, {"success": True, "result": srv.catch_all})
                rid = self.path.rsplit("/", 1)[-1]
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
        generated_repo=container.cloudflare_email_repo,
    )
    with pytest.raises(SessionRevokedError):
        await svc.get_domain_overview("xaykenhyoutube.vn")


@pytest.mark.integration
async def test_cloudflare_bulk_generate_catch_all_sequential_random_dedup_and_excel(
    authed_container, mock_cf_server, tmp_path: Path
) -> None:
    from app.modules.cloudflare_email.models import BulkGenerateRequest

    cf_client = CloudflareEmailClient(base_url=mock_cf_server.url, allow_insecure_test_url=True)
    svc = CloudflareEmailService(
        cf_client,
        authed_container.credentials,
        authed_container.auth_manager,
        authed_container.audit_service,
        generated_repo=authed_container.cloudflare_email_repo,
        default_domain="xaykenhyoutube.vn",
    )
    await svc.save_api_token(mock_cf_server.VALID_TOKEN)

    # 1. Catch-all mode: generate 100 sequential addresses project001..project100 (no per-rule API limit!)
    progress_hits: list[tuple[int, int]] = []
    res_100 = await svc.bulk_generate_emails(
        BulkGenerateRequest(
            domain="xaykenhyoutube.vn",
            prefix="project",
            count=100,
            start_index=1,
            naming_style="SEQUENTIAL",
            mode="CATCH_ALL",
            destination_email="inbox@hanamedia.vn",
            auto_enable_catch_all=True,
        ),
        progress_cb=lambda c, t: progress_hits.append((c, t)),
    )
    assert res_100.created_count == 100
    assert res_100.skipped_duplicates == 0
    assert res_100.catch_all_configured is True
    assert res_100.generated_emails[0] == "project001@xaykenhyoutube.vn"
    assert res_100.generated_emails[-1] == "project100@xaykenhyoutube.vn"
    assert progress_hits[-1] == (100, 100)
    # Catch-all enabled on Cloudflare without creating 100 individual rules
    assert mock_cf_server.catch_all["enabled"] is True
    assert len(mock_cf_server.rules) == 1

    # 2. Re-running from start_index=1 skips project001..project100 and generates project101..project105
    res_dedup = await svc.bulk_generate_emails(
        BulkGenerateRequest(
            domain="xaykenhyoutube.vn",
            prefix="project",
            count=5,
            start_index=1,
            naming_style="SEQUENTIAL",
            mode="CATCH_ALL",
            destination_email="inbox@hanamedia.vn",
            auto_enable_catch_all=False,
        )
    )
    assert res_dedup.created_count == 5
    assert res_dedup.skipped_duplicates == 100
    assert res_dedup.generated_emails[0] == "project101@xaykenhyoutube.vn"

    # 3. Random naming style in Catch-all mode
    res_rand = await svc.bulk_generate_emails(
        BulkGenerateRequest(
            domain="xaykenhyoutube.vn",
            prefix="team",
            count=10,
            naming_style="RANDOM",
            mode="CATCH_ALL",
            destination_email="inbox@hanamedia.vn",
            auto_enable_catch_all=False,
        )
    )
    assert res_rand.created_count == 10
    assert len(set(res_rand.generated_emails)) == 10
    assert all(e.startswith("team_") and e.endswith("@xaykenhyoutube.vn") for e in res_rand.generated_emails)

    # 4. Cloudflare API mode: creates individual routing rules and stores rule IDs in SQLite
    res_api = await svc.bulk_generate_emails(
        BulkGenerateRequest(
            domain="xaykenhyoutube.vn",
            prefix="vip",
            count=3,
            start_index=1,
            naming_style="SEQUENTIAL",
            mode="CLOUDFLARE_API",
            destination_email="inbox@hanamedia.vn",
        )
    )
    assert res_api.created_count == 3
    assert len(mock_cf_server.rules) == 4  # 1 initial + 3 newly created
    api_rows = svc.list_generated_emails(domain="xaykenhyoutube.vn", mode="CLOUDFLARE_API")
    assert len(api_rows) == 3
    assert all(r.cloudflare_rule_id.startswith("rule-") for r in api_rows)

    # 5. Cloudflare API mode enforces 200 rules/domain ceiling cleanly
    with pytest.raises(ValidationError, match="200"):
        await svc.bulk_generate_emails(
            BulkGenerateRequest(
                domain="xaykenhyoutube.vn",
                prefix="overflow",
                count=200,
                naming_style="SEQUENTIAL",
                mode="CLOUDFLARE_API",
                destination_email="inbox@hanamedia.vn",
            )
        )

    # 6. Export Excel contains all 3 worksheets including Generated Bulk Emails (118 rows)
    xlsx = await svc.export_to_excel(
        domain="xaykenhyoutube.vn",
        rules=[],
        destinations=[],
        output_dir=tmp_path / "bulk_xlsx",
    )
    wb = load_workbook(xlsx)
    assert "Generated Bulk Emails" in wb.sheetnames
    bulk_rows = list(wb["Generated Bulk Emails"].iter_rows(values_only=True))
    wb.close()
    assert len(bulk_rows) == 119  # 1 header + 118 generated emails

    # 7. Delete selected generated records
    deleted = await svc.delete_generated_emails([api_rows[0].id])
    assert deleted == 1

