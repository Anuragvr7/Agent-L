"""Parsing tests with sample payloads shaped like each public API's documented response."""
from app import db
from app.scrapers import greenhouse, lever, remoteok, remotive, save_jobs


def test_greenhouse(monkeypatch):
    monkeypatch.setattr(greenhouse, "get_json", lambda url, params=None: {"jobs": [{
        "id": 42, "title": "Backend Engineer", "location": {"name": "Remote"}, "updated_at": "2026-12-01",
        "absolute_url": "https://boards.greenhouse.io/acme/jobs/42", "company_name": "Acme",
        "content": "&lt;p&gt;Python &amp;amp; AWS. To apply email jobs@acme.com&lt;/p&gt;"}]})
    j = greenhouse.fetch("acme")[0]
    assert j["external_id"] == "acme:42" and "Python & AWS" in j["description"]
    save_jobs([j])
    row = db.one("SELECT * FROM jobs")
    assert row["apply_method"] == "greenhouse"  # form beats email when both exist


def test_lever(monkeypatch):
    monkeypatch.setattr(lever, "get_json", lambda url, params=None: [{
        "id": "abc", "text": "Python Developer", "categories": {"location": "Bengaluru"},
        "hostedUrl": "https://jobs.lever.co/acme/abc", "applyUrl": "https://jobs.lever.co/acme/abc/apply",
        "descriptionPlain": "We use FastAPI", "lists": [{"text": "Requirements", "content": "<li>Postgres</li>"}],
        "additionalPlain": "", "createdAt": 1}])
    j = lever.fetch("acme")[0]
    assert j["apply_url"].endswith("/apply") and "Postgres" in j["description"]


def test_remoteok_skips_legal_notice(monkeypatch):
    monkeypatch.setattr(remoteok, "get_json", lambda url, params=None: [
        {"legal": "notice"},
        {"id": "9", "position": "Backend Engineer", "company": "X", "url": "https://remoteok.com/j/9",
         "description": "<p>python</p>", "tags": ["python"], "date": "2026-12-01"}])
    assert [j["external_id"] for j in remoteok.fetch()] == ["9"]


def test_remotive_dedupes(monkeypatch):
    payload = {"jobs": [{"id": 1, "title": "Python Dev", "company_name": "Y", "url": "https://remotive.com/1",
                         "candidate_required_location": "India", "description": "x", "publication_date": "d"}]}
    monkeypatch.setattr(remotive, "get_json", lambda url, params=None: payload)
    assert len(remotive.fetch({"search": {"titles": ["python", "backend"]}})) == 1
