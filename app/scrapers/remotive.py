"""Remotive public API (https://remotive.com/api/remote-jobs)."""
from .http import get_json


def fetch(profile: dict) -> list[dict]:
    from . import html_to_text
    out, seen = [], set()
    for term in (profile.get("search", {}).get("titles") or [""])[:5]:
        data = get_json("https://remotive.com/api/remote-jobs", {"search": term, "limit": 100})
        for j in data.get("jobs", []):
            if j["id"] in seen:
                continue
            seen.add(j["id"])
            out.append({
                "source": "remotive",
                "external_id": str(j["id"]),
                "company": j.get("company_name"),
                "title": j.get("title"),
                "location": j.get("candidate_required_location") or "Remote",
                "url": j.get("url"),
                "apply_url": j.get("url"),
                "description": html_to_text(j.get("description")),
                "posted_at": j.get("publication_date"),
            })
    return out
