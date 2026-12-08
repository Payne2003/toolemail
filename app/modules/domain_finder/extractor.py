"""HTML business contact extractor prioritizing Contact, About, Support, Footer, and B2B prefixes."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from email_validator import EmailNotValidError, validate_email

PRIORITY_BUSINESS_PREFIXES: tuple[str, ...] = (
    "info",
    "contact",
    "support",
    "sales",
    "business",
    "marketing",
    "office",
    "service",
)

_PRIORITY_RANK = {prefix: idx for idx, prefix in enumerate(PRIORITY_BUSINESS_PREFIXES)}

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,24}\b")

_IGNORED_EXTENSIONS = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".css", ".js", ".woff", ".woff2", ".pdf", ".zip"
})

_PRIORITY_LINK_KEYWORDS = (
    "contact",
    "lien-he",
    "about",
    "gioi-thieu",
    "support",
    "ho-tro",
    "help",
    "sales",
    "company",
    "team",
    "imprint",
    "impressum",
)


@dataclass
class ExtractedEmail:
    email: str
    domain: str
    source_url: str
    section: str
    priority: int
    company_hint: str = ""


def _clean_candidate(raw: str) -> tuple[str, str, str] | None:
    candidate = raw.strip().strip(".,;:<>()[]{}\"'").lower()
    if any(candidate.endswith(ext) for ext in _IGNORED_EXTENSIONS):
        return None
    if "example.com" in candidate or "example.org" in candidate or "sentry.io" in candidate:
        return None
    try:
        res = validate_email(candidate, check_deliverability=False)
        return res.normalized.lower(), res.local_part.lower(), res.domain.lower()
    except EmailNotValidError:
        return None


def extract_company_name(soup: BeautifulSoup, fallback_domain: str) -> str:
    """Extract organization/company display name from HTML metadata or title."""
    og = soup.find("meta", attrs={"property": "og:site_name"})
    if og and og.get("content"):
        return str(og["content"]).strip()[:180]
    if soup.title and soup.title.string:
        title = soup.title.string.strip()
        for sep in ("|", "—", "–", " - "):
            if sep in title:
                title = title.split(sep)[-1].strip() or title.split(sep)[0].strip()
                break
        if title:
            return title[:180]
    return fallback_domain


def extract_business_emails(
    html: str,
    source_url: str,
    target_domain: str,
    *,
    only_same_or_business: bool = True,
) -> list[ExtractedEmail]:
    """Extract publicly published business contact emails from HTML (mailto, footer, contact/body).

    Never guesses personal emails; only extracts explicitly published addresses on the page.
    Prioritizes info@, contact@, support@, sales@, business@, marketing@, office@, service@.
    """
    soup = BeautifulSoup(html or "", "lxml")
    company_hint = extract_company_name(soup, target_domain)

    # Remove script/style noise
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    found: dict[str, ExtractedEmail] = {}

    def _record(raw_email: str, section: str) -> None:
        cleaned = _clean_candidate(raw_email)
        if cleaned is None:
            return
        normalized, local_part, email_domain = cleaned
        if only_same_or_business:
            same_domain = email_domain == target_domain or email_domain.endswith("." + target_domain)
            if not same_domain and local_part not in _PRIORITY_RANK:
                return
        rank = _PRIORITY_RANK.get(local_part, 50)
        # Boost emails found in footer or mailto links slightly in ordering tie-break
        existing = found.get(normalized)
        if existing is None or rank < existing.priority:
            found[normalized] = ExtractedEmail(
                email=normalized,
                domain=email_domain,
                source_url=source_url,
                section=section,
                priority=rank,
                company_hint=company_hint,
            )

    # 1. Explicit mailto: anchors
    for a in soup.find_all("a", href=True):
        href = str(a["href"]).strip()
        if href.lower().startswith("mailto:"):
            addr = href[7:].split("?", 1)[0]
            _record(addr, "mailto")

    # 2. Footer section explicitly analyzed first
    for footer in soup.find_all("footer"):
        for match in _EMAIL_RE.findall(footer.get_text(" ", strip=True)):
            _record(match, "footer")

    # 3. Full visible document text (Contact / About / Support / Body)
    for match in _EMAIL_RE.findall(soup.get_text(" ", strip=True)):
        _record(match, "body")

    return sorted(found.values(), key=lambda e: (e.priority, e.email))


def extract_priority_links(html: str, base_url: str, target_domain: str) -> list[str]:
    """Discover same-domain Contact, About, Support, and Footer links for bounded crawling."""
    soup = BeautifulSoup(html or "", "lxml")
    scored: list[tuple[int, str]] = []
    seen: set[str] = set()

    for a in soup.find_all("a", href=True):
        href = str(a["href"]).strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        full = urljoin(base_url, href).split("#", 1)[0]
        parsed = urlparse(full)
        if parsed.scheme.lower() not in ("http", "https"):
            continue
        host = (parsed.hostname or "").lower().removeprefix("www.")
        if host != target_domain and not host.endswith("." + target_domain):
            continue
        if any(parsed.path.lower().endswith(ext) for ext in _IGNORED_EXTENSIONS):
            continue
        if full in seen:
            continue
        seen.add(full)

        haystack = f"{parsed.path.lower()} {a.get_text(' ', strip=True).lower()}"
        score = 100
        for idx, kw in enumerate(_PRIORITY_LINK_KEYWORDS):
            if kw in haystack:
                score = idx
                break
        if score < 100:
            scored.append((score, full))

    scored.sort(key=lambda item: (item[0], len(item[1])))
    return [url for _, url in scored]
