"""Country Email Finder tests: 50 US states, authorized directory API, address-based country accuracy."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.core.exceptions import ConfigurationError
from app.modules.country_finder.finder import CountryFinderService, CountrySearchQuery
from app.modules.country_finder.geo_data import PRIORITY_COUNTRIES, US_STATES
from app.modules.domain_finder.crawler import DomainCrawlerService
from app.security.credential_store import CredentialStore


def test_geo_datasets_contain_all_50_us_states_and_priority_countries() -> None:
    assert len(US_STATES) == 50
    country_names = {name for _, name in PRIORITY_COUNTRIES}
    for required in ("United States", "Canada", "United Kingdom", "Australia", "Germany", "France", "Vietnam"):
        assert required in country_names


@pytest.mark.integration
async def test_country_finder_filters_strictly_by_verified_business_address() -> None:
    directory_items = [
        {
            "company": "Pacific Media LLC",
            "website": "https://pacificmedia.test",
            "address_country": "US",
            "address_state": "CA",
            "address_city": "Los Angeles",
            "industry": "Media & Entertainment",
            "emails": ["contact@pacificmedia.test"],
        },
        {
            "company": "Toronto Studio Inc",
            "website": "https://torontostudio.com",  # .com TLD but Canadian address!
            "address_country": "Canada",
            "address_state": "Ontario",
            "address_city": "Toronto",
            "industry": "Media & Entertainment",
            "emails": ["info@torontostudio.com"],
        },
        {
            "company": "No Address Corp",
            "website": "https://noaddress.us",  # .us TLD but NO verified address -> MUST be excluded!
            "address_country": "",
            "emails": ["info@noaddress.us"],
        },
    ]

    class DirectoryHandler(BaseHTTPRequestHandler):
        def log_message(self, _fmt, *_args):
            return

        def do_GET(self):  # noqa: N802
            raw = json.dumps({"results": directory_items}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), DirectoryHandler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        finder = CountryFinderService(
            DomainCrawlerService(),
            CredentialStore(memory_only=True),
            directory_api_url=f"http://127.0.0.1:{httpd.server_port}/directory",
            allow_loopback_for_tests=True,
        )
        leads = await finder.search(
            CountrySearchQuery(
                country="United States",
                state="California",
                city="Los Angeles",
                industry="Media & Entertainment",
            )
        )
        assert len(leads) == 1
        assert leads[0].company == "Pacific Media LLC"
        assert leads[0].country == "United States"
        assert leads[0].state == "California"
        assert leads[0].emails == ["contact@pacificmedia.test"]
    finally:
        httpd.shutdown()
        httpd.server_close()


async def test_country_finder_requires_configured_directory_api() -> None:
    finder = CountryFinderService(DomainCrawlerService(), CredentialStore(memory_only=True), directory_api_url="")
    with pytest.raises(ConfigurationError):
        await finder.search(CountrySearchQuery(country="United States"))
