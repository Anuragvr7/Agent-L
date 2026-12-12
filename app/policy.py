"""Hard rules the agent never breaks, whatever the settings say.

1. No automated applications on platforms that ban bots (LinkedIn, Naukri ...).
2. Never tick terms / consent / certification boxes, never create accounts,
   never solve CAPTCHAs. Those are handed back to you as "needs you".
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

BLOCKED_DOMAINS = {
    "linkedin.com",
    "lnkd.in",
    "naukri.com",
    "naukrigulf.com",
}

# Label text that marks a box only the human may tick.
CONSENT_PATTERN = re.compile(
    r"\b(agree|terms|conditions|consent|certif|attest|acknowledg|privacy|gdpr|"
    r"declar|confirm that|i understand|authori[sz]e|truthful|accurate and complete|"
    r"signature|e-?sign)\w*",
    re.IGNORECASE,
)

ACCOUNT_PATTERN = re.compile(
    r"(create (an |your )?account|sign up|register|set a password|confirm password|log ?in to apply|sign in to apply)",
    re.IGNORECASE,
)


def host_of(url: str | None) -> str:
    if not url:
        return ""
    try:
        return (urlparse(url if "://" in url else "https://" + url).hostname or "").lower()
    except ValueError:
        return ""


def is_blocked_url(url: str | None) -> bool:
    h = host_of(url)
    return any(h == d or h.endswith("." + d) for d in BLOCKED_DOMAINS)


def is_blocked_email(email: str | None) -> bool:
    if not email or "@" not in email:
        return False
    domain = email.rsplit("@", 1)[1].lower()
    return any(domain == d or domain.endswith("." + d) for d in BLOCKED_DOMAINS)


def is_consent_label(text: str) -> bool:
    return bool(CONSENT_PATTERN.search(text or ""))


def needs_account(text: str) -> bool:
    return bool(ACCOUNT_PATTERN.search(text or ""))
