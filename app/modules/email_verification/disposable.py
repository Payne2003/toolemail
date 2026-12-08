"""Curated registry of common disposable/temporary email domains and free consumer webmail providers."""

from __future__ import annotations

DISPOSABLE_DOMAINS: frozenset[str] = frozenset({
    "10minutemail.com",
    "10minutemail.net",
    "20minutemail.com",
    "dispostable.com",
    "dropmail.me",
    "fakeinbox.com",
    "getairmail.com",
    "getnada.com",
    "guerrillamail.biz",
    "guerrillamail.com",
    "guerrillamail.de",
    "guerrillamail.net",
    "guerrillamail.org",
    "mailcatch.com",
    "maildrop.cc",
    "mailinator.com",
    "mailnesia.com",
    "mintemail.com",
    "moakt.com",
    "mohmal.com",
    "mytemp.email",
    "sharklasers.com",
    "spam4.me",
    "spamgourmet.com",
    "temp-mail.io",
    "temp-mail.org",
    "tempail.com",
    "tempmail.com",
    "tempmail.net",
    "throwawaymail.com",
    "trashmail.com",
    "trashmail.net",
    "yopmail.com",
    "yopmail.fr",
    "yopmail.net",
})

FREE_CONSUMER_DOMAINS: frozenset[str] = frozenset({
    "gmail.com",
    "googlemail.com",
    "yahoo.com",
    "yahoo.co.uk",
    "yahoo.com.vn",
    "hotmail.com",
    "outlook.com",
    "live.com",
    "msn.com",
    "icloud.com",
    "me.com",
    "aol.com",
    "proton.me",
    "protonmail.com",
    "zoho.com",
    "gmx.com",
    "yandex.com",
    "mail.com",
})


def is_disposable_domain(domain: str) -> bool:
    clean = str(domain or "").strip().lower().rstrip(".")
    if clean in DISPOSABLE_DOMAINS:
        return True
    return any(clean.endswith("." + d) for d in DISPOSABLE_DOMAINS)


def is_free_consumer_domain(domain: str) -> bool:
    clean = str(domain or "").strip().lower().rstrip(".")
    return clean in FREE_CONSUMER_DOMAINS
