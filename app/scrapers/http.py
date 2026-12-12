import requests

HEADERS = {"User-Agent": "personal-job-agent/1.0 (+self-hosted)"}


def get_json(url: str, params: dict | None = None, timeout: int = 30):
    r = requests.get(url, params=params, headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    return r.json()
