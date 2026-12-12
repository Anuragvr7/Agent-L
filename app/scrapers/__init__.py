"""Job sources. Each scraper returns a list of dicts with the job fields used in db.jobs.

Only public, documented JSON endpoints are used (no login, no LinkedIn/Naukri).
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from .. import db, policy
from . import greenhouse, lever, remoteok, remotive

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
APPLY_EMAIL_CONTEXT = re.compile(r"(apply|send|email|cv|resume|application)", re.I)


def html_to_text(html: str | None) -> str:
    if not html:
        return ""
    return BeautifulSoup(html, "html.parser").get_text("\n", strip=True)


def find_apply_email(text: str) -> str | None:
    """An address mentioned near words like 'apply' / 'send your resume'."""
    for m in EMAIL_RE.finditer(text or ""):
        window = text[max(0, m.start() - 120): m.start()]
        email = m.group(0).rstrip(".")
        if APPLY_EMAIL_CONTEXT.search(window) and not email.lower().startswith(("noreply", "no-reply", "privacy", "gdpr")):
            return email
    return None


def decide_method(job: dict) -> str:
    """How the agent may apply. 'manual' = you do it yourself."""
    for u in (job.get("apply_url"), job.get("url")):
        if policy.is_blocked_url(u):
            return "manual"
    url = (job.get("apply_url") or job.get("url") or "").lower()
    if "greenhouse.io" in url:
        return "greenhouse"
    if "jobs.lever.co" in url:
        return "lever"
    if job.get("apply_email") and not policy.is_blocked_email(job["apply_email"]):
        return "email"
    return "manual"


def save_jobs(jobs: list[dict]) -> int:
    """Insert new jobs; returns how many were new."""
    new = 0
    with db.tx() as c:
        for j in jobs:
            j.setdefault("apply_email", find_apply_email(j.get("description", "")))
            j["apply_method"] = decide_method(j)
            cur = c.execute(
                """INSERT OR IGNORE INTO jobs(source, external_id, company, title, location, url,
                   apply_url, apply_email, description, posted_at, apply_method)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (j["source"], str(j["external_id"]), j.get("company"), j.get("title"), j.get("location"),
                 j.get("url"), j.get("apply_url"), j.get("apply_email"), j.get("description"),
                 j.get("posted_at"), j["apply_method"]),
            )
            new += cur.rowcount
    return new


def scrape_all(profile: dict) -> dict:
    src = profile.get("sources", {}) or {}
    results: dict[str, int] = {}
    tasks = []
    for token in src.get("greenhouse", []) or []:
        tasks.append((f"greenhouse:{token}", lambda t=token: greenhouse.fetch(t)))
    for company in src.get("lever", []) or []:
        tasks.append((f"lever:{company}", lambda t=company: lever.fetch(t)))
    if src.get("remoteok"):
        tasks.append(("remoteok", remoteok.fetch))
    if src.get("remotive"):
        tasks.append(("remotive", lambda: remotive.fetch(profile)))
    for name, fn in tasks:
        try:
            jobs = fn()
            results[name] = save_jobs(jobs)
        except Exception as e:  # one broken source must not stop the run
            db.log("scrape_error", f"{name}: {e}")
            results[name] = -1
    return results
