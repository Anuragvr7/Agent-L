"""Lever public Postings API: https://github.com/lever/postings-api"""
from .http import get_json


def fetch(company: str) -> list[dict]:
    from . import html_to_text
    data = get_json(f"https://api.lever.co/v0/postings/{company}", {"mode": "json"})
    out = []
    for j in data:
        cats = j.get("categories") or {}
        desc = (j.get("descriptionPlain") or html_to_text(j.get("description"))) + "\n" + "\n".join(
            f"{l.get('text', '')}\n{html_to_text(l.get('content'))}" for l in j.get("lists", [])
        )
        out.append({
            "source": "lever",
            "external_id": f"{company}:{j['id']}",
            "company": company,
            "title": j.get("text"),
            "location": cats.get("location", ""),
            "url": j.get("hostedUrl"),
            "apply_url": j.get("applyUrl") or (j.get("hostedUrl", "") + "/apply"),
            "description": desc + "\n" + (j.get("additionalPlain") or ""),
            "posted_at": str(j.get("createdAt", "")),
        })
    return out
