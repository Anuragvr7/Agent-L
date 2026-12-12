from app.matcher import score_jobs

RESUME = "Backend engineer. Python, FastAPI, PostgreSQL, AWS, Docker, Kubernetes, distributed systems, REST APIs."
SEARCH = {"titles": ["backend engineer", "python developer"], "must_have": ["python", "fastapi", "aws"],
          "exclude": ["intern"], "locations": ["remote", "india"]}


def test_ranking_and_filters():
    jobs = [
        {"id": 1, "title": "Senior Backend Engineer", "location": "Remote", "description": "Python FastAPI AWS PostgreSQL Docker APIs"},
        {"id": 2, "title": "Backend Engineer", "location": "Remote", "description": "Java Spring Oracle mainframe COBOL"},
        {"id": 3, "title": "Backend Engineer Intern", "location": "Remote", "description": "Python FastAPI"},
        {"id": 4, "title": "Backend Engineer", "location": "Berlin, Germany", "description": "Python FastAPI AWS"},
        {"id": 5, "title": "Graphic Designer", "location": "Remote", "description": "Figma"},
    ]
    s = {j["id"]: j for j in score_jobs(jobs, RESUME, SEARCH)}
    assert s[1]["score"] > s[2]["score"] > 0
    assert s[3]["score"] == 0 and "excluded" in s[3]["score_reasons"]
    assert s[4]["score"] == 0 and "location" in s[4]["score_reasons"]
    assert s[5]["score"] == 0
