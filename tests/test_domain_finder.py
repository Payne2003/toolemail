"""Domain Email Finder tests: TXT/CSV/XLSX parser, HTML extractor, and real HTTP crawler."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from openpyxl import Workbook

from app.modules.domain_finder.crawler import CrawlOptions, DomainCrawlerService
from app.modules.domain_finder.extractor import extract_business_emails, extract_priority_links
from app.modules.domain_finder.parser import DomainTarget, parse_domain_file, parse_domain_text


def test_parse_domain_text_and_dedup() -> None:
    targets = parse_domain_text(
        """
        # comment
        https://www.acme-corp.com/about
        acme-corp.com
        beta-media.io
        not a valid domain
        """
    )
    assert [t.domain for t in targets] == ["acme-corp.com", "beta-media.io"]


def test_parse_domain_files_txt_csv_xlsx(tmp_path: Path) -> None:
    txt = tmp_path / "domains.txt"
    txt.write_text("alpha.com\nhttps://beta.org/contact\n", encoding="utf-8")
    assert [t.domain for t in parse_domain_file(txt)] == ["alpha.com", "beta.org"]

    csv_file = tmp_path / "domains.csv"
    csv_file.write_text(
        "domain,company,country\ngamma.io,Gamma LLC,United States\n",
        encoding="utf-8",
    )
    csv_res = parse_domain_file(csv_file)
    assert len(csv_res) == 1
    assert csv_res[0].company == "Gamma LLC"
    assert csv_res[0].country == "United States"

    xlsx_file = tmp_path / "domains.xlsx"
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["website", "company", "industry"])
    ws.append(["https://delta.co", "Delta Studio", "Media"])
    wb.save(xlsx_file)
    wb.close()
    xlsx_res = parse_domain_file(xlsx_file)
    assert len(xlsx_res) == 1
    assert xlsx_res[0].domain == "delta.co"
    assert xlsx_res[0].industry == "Media"


def test_extract_business_emails_prioritizes_b2b_prefixes() -> None:
    html = """
    <html>
      <head><title>Contact | Acme Studio</title></head>
      <body>
        <p>Reach general desk at randomperson@acme.io or sales@acme.io</p>
        <a href="mailto:info@acme.io">Email Info</a>
        <a href="/contact">Contact Us</a>
        <a href="/about">About</a>
        <footer>Support: support@acme.io | office@acme.io</footer>
      </body>
    </html>
    """
    found = extract_business_emails(html, "https://acme.io/contact", "acme.io")
    addrs = [e.email for e in found]
    assert addrs[0] == "info@acme.io"
    assert "support@acme.io" in addrs
    assert "sales@acme.io" in addrs
    assert "office@acme.io" in addrs
    assert found[0].company_hint == "Acme Studio"

    links = extract_priority_links(html, "https://acme.io/", "acme.io")
    assert "https://acme.io/contact" in links
    assert "https://acme.io/about" in links


@pytest.mark.integration
async def test_crawler_visits_home_contact_footer_and_stops_on_403() -> None:
    pages = {
        "/robots.txt": (200, "text/plain", "User-agent: *\nDisallow: /private\n"),
        "/": (
            200,
            "text/html",
            "<html><head><title>Demo Co</title></head><body>"
            '<a href="/contact">Contact</a><a href="/private">Private</a>'
            "<footer>hello: info@demo-local.io</footer></body></html>",
        ),
        "/contact": (
            200,
            "text/html",
            "<html><body>Email us: contact@demo-local.io and sales@demo-local.io</body></html>",
        ),
        "/private": (
            200,
            "text/html",
            "<html><body>secret@demo-local.io</body></html>",
        ),
        "/blocked": (403, "text/html", "Forbidden"),
    }

    class SiteHandler(BaseHTTPRequestHandler):
        def log_message(self, _fmt, *_args):
            return

        def do_GET(self):  # noqa: N802
            code, ctype, body = pages.get(self.path, (404, "text/plain", "Not Found"))
            raw = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), SiteHandler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{httpd.server_port}"
        crawler = DomainCrawlerService()
        res = await crawler.crawl_domain(
            DomainTarget(domain="127.0.0.1", start_url=f"{base}/"),
            CrawlOptions(max_depth=2, max_pages=5, rate_limit_rps=10.0, allow_loopback_for_tests=True),
        )
        # Note: extractor keeps priority business prefixes (info@, contact@, sales@)
        emails = {e.email for e in res.emails}
        assert "info@demo-local.io" in emails
        assert "contact@demo-local.io" in emails
        assert "sales@demo-local.io" in emails
        assert "secret@demo-local.io" not in emails  # robots.txt respected

        # Verify 403 triggers clean stop
        res_403 = await crawler.crawl_domain(
            DomainTarget(domain="127.0.0.1", start_url=f"{base}/blocked"),
            CrawlOptions(max_depth=1, max_pages=2, rate_limit_rps=10.0, allow_loopback_for_tests=True),
        )
        assert res_403.stopped_by_access_control is True
    finally:
        httpd.shutdown()
        httpd.server_close()
