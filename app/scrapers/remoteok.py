"""RemoteOK public API (https://remoteok.com/api). Their terms ask for a link back to RemoteOK."""
from .http import get_json


def fetch() -> list[dict]:
    from . import html_to_text
    data = get_json("https://remoteok.com/api")
    out = []
    for j in data:
        if not isinstance(j, dict) or "id" not in j:
            continue  # first element is a legal notice
        out.append({
            "source": "remoteok",
            "external_id": str(j["id"]),
            "company": j.get("company"),
            "title": j.get("position"),
            "location": j.get("location") or "Remote",
            "url": j.get("url"),
            "apply_url": j.get("apply_url") or j.get("url"),
            "description": html_to_text(j.get("description")) + "\nTags: " + ", ".join(j.get("tags") or []),
            "posted_at": j.get("date"),
        })
    return out
