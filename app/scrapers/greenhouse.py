"""Greenhouse public Job Board API: https://developers.greenhouse.io/job-board.html"""
from .http import get_json


def fetch(board_token: str) -> list[dict]:
    from . import html_to_text
    import html as htmllib
    data = get_json(f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs", {"content": "true"})
    out = []
    for j in data.get("jobs", []):
        out.append({
            "source": "greenhouse",
            "external_id": f"{board_token}:{j['id']}",
            "company": (j.get("company_name") or board_token),
            "title": j.get("title"),
            "location": (j.get("location") or {}).get("name", ""),
            "url": j.get("absolute_url"),
            "apply_url": j.get("absolute_url"),
            "description": html_to_text(htmllib.unescape(j.get("content") or "")),
            "posted_at": j.get("updated_at"),
        })
    return out
