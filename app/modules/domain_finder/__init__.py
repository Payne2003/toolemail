"""Domain Email Finder module: domain/file parsing, HTML contact extraction, and compliant async crawling."""

from app.modules.domain_finder.crawler import CrawlOptions, CrawlResult, DomainCrawlerService
from app.modules.domain_finder.extractor import (
    PRIORITY_BUSINESS_PREFIXES,
    ExtractedEmail,
    extract_business_emails,
    extract_priority_links,
)
from app.modules.domain_finder.parser import DomainTarget, parse_domain_file, parse_domain_text

__all__ = [
    "CrawlOptions",
    "CrawlResult",
    "DomainCrawlerService",
    "DomainTarget",
    "ExtractedEmail",
    "PRIORITY_BUSINESS_PREFIXES",
    "extract_business_emails",
    "extract_priority_links",
    "parse_domain_file",
    "parse_domain_text",
]
