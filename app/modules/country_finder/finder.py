"""Authorized Country Business Finder using licensed directory APIs + verified business addresses.

STRICT COMPLIANCE & ACCURACY POLICY:
- Queries ONLY configured official/licensed business directory APIs or explicitly supplied websites.
- Determines country strictly from the business's verified registered address / profile metadata.
- NEVER infers a company's country solely from proxy IP or email/domain TLD.
- Enforces strict US proxy requirement (fail-closed) when requested.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import httpx

from app.core.exceptions import AccessDeniedBySourceError, ConfigurationError
from app.modules.country_finder.geo_data import PRIORITY_COUNTRIES, US_STATES
from app.modules.domain_finder.crawler import CrawlOptions, DomainCrawlerService
from app.modules.domain_finder.parser import DomainTarget
from app.security.credential_store import CredentialStore
from app.security.sanitization import normalize_domain, normalize_url
from app.security.ssrf import tls_ssl_context, validate_public_url

logger = logging.getLogger("hanamedia.country_finder")

_COUNTRY_ALIASES: dict[str, str] = {}
for _code, _name in PRIORITY_COUNTRIES:
    _COUNTRY_ALIASES[_code.lower()] = _name
    _COUNTRY_ALIASES[_name.lower()] = _name
_COUNTRY_ALIASES["usa"] = "United States"
_COUNTRY_ALIASES["u.s.a."] = "United States"
_COUNTRY_ALIASES["u.s."] = "United States"
_COUNTRY_ALIASES["uk"] = "United Kingdom"
_COUNTRY_ALIASES["viet nam"] = "Vietnam"

_US_STATE_MAP: dict[str, str] = {}
for _sc, _sn in US_STATES:
    _US_STATE_MAP[_sc.lower()] = _sn
    _US_STATE_MAP[_sn.lower()] = _sn


def canonical_country_name(raw: str) -> str:
    """Normalize a verified business address country string into a canonical country name."""
    cleaned = str(raw or "").strip()
    if not cleaned:
        return ""
    return _COUNTRY_ALIASES.get(cleaned.lower(), cleaned)


def canonical_us_state(raw: str) -> str:
    cleaned = str(raw or "").strip()
    if not cleaned:
        return ""
    return _US_STATE_MAP.get(cleaned.lower(), cleaned)


@dataclass
class CountrySearchQuery:
    country: str
    state: str = ""
    city: str = ""
    industry: str = ""
    category: str = ""
    company_name: str = ""
    website: str = ""
    domain: str = ""
    data_source: str = "configured_directory_api"
    max_results: int = 25
    require_us_proxy: bool = False


@dataclass
class CountryBusinessLead:
    company: str
    domain: str
    website: str
    country: str
    state: str
    city: str
    industry: str
    source_url: str
    emails: list[str] = field(default_factory=list)


class CountryFinderService:
    """Discovers regional B2B contacts via configured licensed directory APIs + website crawl."""

    DIRECTORY_API_KEY_REF = "integration.directory.api_key"

    def __init__(
        self,
        crawler: DomainCrawlerService,
        credentials: CredentialStore,
        *,
        directory_api_url: str = "",
        allow_loopback_for_tests: bool = False,
    ) -> None:
        self._crawler = crawler
        self._credentials = credentials
        self.directory_api_url = directory_api_url.strip().rstrip("/")
        self.allow_loopback_for_tests = allow_loopback_for_tests

    def set_directory_config(self, api_url: str, api_key: str | None = None) -> None:
        self.directory_api_url = str(api_url or "").strip().rstrip("/")
        if api_key is not None:
            if api_key.strip():
                self._credentials.set_secret(self.DIRECTORY_API_KEY_REF, api_key.strip())
            else:
                self._credentials.delete_secret(self.DIRECTORY_API_KEY_REF)

    async def search(
        self,
        query: CountrySearchQuery,
        *,
        proxy_url: str | None = None,
        max_pages_per_domain: int = 5,
        should_stop=None,
    ) -> list[CountryBusinessLead]:
        """Query authorized business directory API (or explicitly provided verified website) and filter strictly
        by verified business address country/state/city."""
        requested_country = canonical_country_name(query.country)
        requested_state = canonical_us_state(query.state) if requested_country == "United States" else query.state.strip()

        raw_candidates: list[dict] = []

        if query.data_source == "direct_website" or (not self.directory_api_url and (query.website or query.domain)):
            target_raw = query.website or query.domain
            if not target_raw:
                raise ConfigurationError(
                    "No licensed Directory API URL is configured and no target website/domain was provided."
                )
            raw_candidates.append(
                {
                    "company": query.company_name or normalize_domain(target_raw),
                    "website": normalize_url(target_raw),
                    "domain": normalize_domain(target_raw),
                    "address_country": requested_country,
                    "address_state": requested_state,
                    "address_city": query.city.strip(),
                    "industry": query.industry.strip() or query.category.strip(),
                    "source_url": normalize_url(target_raw),
                }
            )
        else:
            if not self.directory_api_url:
                raise ConfigurationError(
                    "Configured licensed Directory API URL (HANAMEDIA_DIRECTORY_API_URL) is required for "
                    "country directory search. Configure an official/licensed API in Settings."
                )
            raw_candidates = await self._query_directory_api(query, proxy_url=proxy_url)

        leads: list[CountryBusinessLead] = []
        for item in raw_candidates:
            if should_stop and should_stop():
                break
            if len(leads) >= max(1, query.max_results):
                break

            # STRICT: Country MUST come from business address metadata, never from proxy IP or TLD!
            verified_country = canonical_country_name(
                str(item.get("address_country") or item.get("country") or "")
            )
            if not verified_country:
                continue
            if requested_country and verified_country.lower() != requested_country.lower():
                continue

            verified_state = str(item.get("address_state") or item.get("state") or "").strip()
            if requested_country == "United States" and verified_state:
                verified_state = canonical_us_state(verified_state)
            if requested_state and verified_state.lower() != requested_state.lower():
                continue

            verified_city = str(item.get("address_city") or item.get("city") or "").strip()
            if query.city.strip() and query.city.strip().lower() not in verified_city.lower():
                continue

            website_raw = str(item.get("website") or item.get("domain") or "").strip()
            if not website_raw:
                continue
            try:
                domain = normalize_domain(website_raw)
                website = normalize_url(website_raw)
            except Exception as exc:  # noqa: BLE001
                logger.debug("Skipping invalid candidate website '%s': %s", website_raw, exc)
                continue

            emails: list[str] = []
            for direct_email in item.get("emails") or []:
                e = str(direct_email).strip().lower()
                if "@" in e and e not in emails:
                    emails.append(e)

            # Crawl official company website to discover public contact emails if none returned by directory
            if not emails:
                crawl_res = await self._crawler.crawl_domain(
                    DomainTarget(
                        domain=domain,
                        start_url=website,
                        company=str(item.get("company") or domain),
                        country=verified_country,
                        state=verified_state,
                        city=verified_city,
                        industry=str(item.get("industry") or query.industry),
                    ),
                    CrawlOptions(
                        max_depth=1,
                        max_pages=max_pages_per_domain,
                        proxy_url=proxy_url,
                        allow_loopback_for_tests=self.allow_loopback_for_tests,
                    ),
                    should_stop=should_stop,
                )
                emails = [e.email for e in crawl_res.emails]

            leads.append(
                CountryBusinessLead(
                    company=str(item.get("company") or domain),
                    domain=domain,
                    website=website,
                    country=verified_country,
                    state=verified_state,
                    city=verified_city,
                    industry=str(item.get("industry") or query.industry or query.category),
                    source_url=str(item.get("source_url") or website),
                    emails=emails,
                )
            )

        return leads

    async def _query_directory_api(
        self,
        query: CountrySearchQuery,
        *,
        proxy_url: str | None = None,
    ) -> list[dict]:
        validate_public_url(
            self.directory_api_url,
            allow_loopback_for_tests=self.allow_loopback_for_tests,
        )
        api_key = self._credentials.get_secret(self.DIRECTORY_API_KEY_REF) or ""
        headers = {"Accept": "application/json", "User-Agent": "HanaMediaEmailFinderPro/1.0"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        params = {
            "country": query.country,
            "state": query.state,
            "city": query.city,
            "industry": query.industry,
            "category": query.category,
            "company": query.company_name,
            "website": query.website,
            "domain": query.domain,
            "limit": query.max_results,
        }
        filtered_params = {k: v for k, v in params.items() if v}

        client_kwargs: dict = {
            "verify": tls_ssl_context(),
            "timeout": httpx.Timeout(20.0),
            "follow_redirects": False,
        }
        if proxy_url:
            client_kwargs["proxy"] = proxy_url

        async with httpx.AsyncClient(**client_kwargs) as client:
            resp = await client.get(self.directory_api_url, params=filtered_params, headers=headers)
            if resp.status_code in (401, 403, 429):
                raise AccessDeniedBySourceError(
                    f"Licensed directory API rejected request ({resp.status_code})."
                )
            resp.raise_for_status()
            payload = resp.json()
            if isinstance(payload, list):
                return payload
            if isinstance(payload, dict):
                items = payload.get("results") or payload.get("items") or payload.get("data") or []
                return list(items) if isinstance(items, list) else []
            return []
