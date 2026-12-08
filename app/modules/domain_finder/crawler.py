"""Compliant async domain crawler with SSRF guard, robots.txt respect, rate/depth/page limits, and proxy enforcement."""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

from app.core.exceptions import AccessDeniedBySourceError, SSRFBlockedError
from app.modules.domain_finder.extractor import (
    ExtractedEmail,
    extract_business_emails,
    extract_priority_links,
)
from app.modules.domain_finder.parser import DomainTarget
from app.security.rate_limiter import AsyncRateLimiter
from app.security.ssrf import SSRFGuard

logger = logging.getLogger("hanamedia.domain_finder.crawler")


@dataclass
class CrawlOptions:
    max_depth: int = 2
    max_pages: int = 10
    rate_limit_rps: float = 1.5
    timeout: float = 15.0
    respect_robots: bool = True
    use_playwright: bool = False
    proxy_url: str | None = None
    allow_loopback_for_tests: bool = False


@dataclass
class CrawlResult:
    target: DomainTarget
    pages_visited: int = 0
    emails: list[ExtractedEmail] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    stopped_by_access_control: bool = False


class DomainCrawlerService:
    """Crawls publicly permitted pages (Home, Contact, About, Support, Footer) within strict bounds."""

    USER_AGENT = "HanaMediaEmailFinderPro/1.0 (+https://hanamedia.vn; compliant B2B crawler)"

    def __init__(self) -> None:
        self._rate_limiter = AsyncRateLimiter(1.5)

    async def _load_robots(self, guard: SSRFGuard, base_url: str, proxy_url: str | None) -> RobotFileParser | None:
        parsed = urlparse(base_url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        try:
            resp = await guard.get(robots_url, proxy_url=proxy_url)
            if resp.status_code == 200 and resp.text:
                rp = RobotFileParser()
                rp.parse(resp.text.splitlines())
                return rp
        except AccessDeniedBySourceError:
            raise
        except Exception:  # noqa: BLE001
            return None
        return None

    async def _fetch_with_optional_playwright(self, url: str, proxy_url: str | None, timeout: float) -> str | None:
        """Optional dynamic HTML rendering via Playwright ONLY if explicitly enabled and Chromium is installed."""
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            logger.info("Playwright package not installed; using static HTTPX rendering.")
            return None

        try:
            async with async_playwright() as pw:
                launch_kwargs: dict = {"headless": True}
                if proxy_url:
                    launch_kwargs["proxy"] = {"server": proxy_url}
                browser = await pw.chromium.launch(**launch_kwargs)
                try:
                    page = await browser.new_page(user_agent=self.USER_AGENT)
                    await page.goto(url, wait_until="domcontentloaded", timeout=int(timeout * 1000))
                    return await page.content()
                finally:
                    await browser.close()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Playwright rendering unavailable for %s: %s", url, type(exc).__name__)
            return None

    async def crawl_domain(
        self,
        target: DomainTarget,
        options: CrawlOptions,
        *,
        should_stop: Callable[[], bool] | None = None,
    ) -> CrawlResult:
        """Crawl a single domain politely within depth/page/rate limits and strict SSRF protection."""
        self._rate_limiter.set_rate(options.rate_limit_rps)
        guard = SSRFGuard(
            timeout=options.timeout,
            user_agent=self.USER_AGENT,
            allow_loopback_for_tests=options.allow_loopback_for_tests,
        )
        result = CrawlResult(target=target)

        robots: RobotFileParser | None = None
        if options.respect_robots:
            try:
                robots = await self._load_robots(guard, target.start_url, options.proxy_url)
            except AccessDeniedBySourceError as exc:
                result.errors.append(str(exc))
                result.stopped_by_access_control = True
                return result

        queue: deque[tuple[str, int]] = deque([(target.start_url, 0)])
        visited: set[str] = set()
        emails_by_addr: dict[str, ExtractedEmail] = {}

        while queue and result.pages_visited < options.max_pages:
            if should_stop and should_stop():
                break

            url, depth = queue.popleft()
            if url in visited:
                continue
            visited.add(url)

            if robots is not None and not robots.can_fetch(self.USER_AGENT, url):
                result.errors.append(f"Disallowed by robots.txt: {url}")
                continue

            await self._rate_limiter.acquire(target.domain)
            try:
                resp = await guard.get(url, proxy_url=options.proxy_url)
            except AccessDeniedBySourceError as exc:
                result.errors.append(str(exc))
                result.stopped_by_access_control = True
                break
            except SSRFBlockedError as exc:
                result.errors.append(str(exc))
                continue
            except Exception as exc:  # noqa: BLE001
                result.errors.append(f"Fetch failed for {url}: {type(exc).__name__}")
                continue

            content_type = resp.headers.get("content-type", "").lower()
            if resp.status_code != 200 or ("html" not in content_type and "text" not in content_type):
                continue

            html = resp.text
            result.pages_visited += 1

            page_emails = extract_business_emails(html, str(resp.url), target.domain)
            if not page_emails and options.use_playwright and depth == 0:
                rendered = await self._fetch_with_optional_playwright(
                    str(resp.url), options.proxy_url, options.timeout
                )
                if rendered:
                    html = rendered
                    page_emails = extract_business_emails(html, str(resp.url), target.domain)

            for found in page_emails:
                prev = emails_by_addr.get(found.email)
                if prev is None or found.priority < prev.priority:
                    emails_by_addr[found.email] = found

            if depth < options.max_depth:
                for next_url in extract_priority_links(html, str(resp.url), target.domain):
                    if next_url not in visited and len(queue) < options.max_pages * 3:
                        queue.append((next_url, depth + 1))

        result.emails = sorted(emails_by_addr.values(), key=lambda e: (e.priority, e.email))
        return result
