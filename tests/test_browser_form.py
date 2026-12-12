"""End-to-end form filling against a local Greenhouse-like page (needs a Chromium)."""
import os
from pathlib import Path

import pytest

from app import config
from app.appliers import form_apply

FIXTURE = Path(__file__).parent / "fixtures" / "greenhouse_form.html"
CHROMIUM = os.getenv("CHROMIUM_PATH") or "/opt/pw-browsers/chromium"
pytestmark = pytest.mark.skipif(not Path(CHROMIUM).exists() and not os.getenv("RUN_BROWSER_TESTS"),
                                reason="no Chromium available")
PROFILE = {"candidate": {"first_name": "Jane", "last_name": "Doe", "email": "j@d.com", "phone": "123"}}


@pytest.fixture
def page_with(tmp_path, monkeypatch):
    if Path(CHROMIUM).exists():
        monkeypatch.setenv("CHROMIUM_PATH", CHROMIUM)
    (config.DATA_DIR / "resume.txt").write_text("Jane Doe resume")

    def make(extra=""):
        p = tmp_path / "form.html"
        p.write_text(FIXTURE.read_text().replace("<!--CONSENT-->", extra))
        return {"apply_url": p.as_uri(), "apply_method": "greenhouse", "company": "Acme"}
    return make


def test_dry_run_fills_but_does_not_submit(page_with, monkeypatch):
    monkeypatch.setenv("SUBMIT_ENABLED", "false")
    status, detail = form_apply.apply(page_with(), "note", PROFILE)
    assert status == "dry_run_ok", detail


def test_live_submit(page_with, monkeypatch):
    monkeypatch.setenv("SUBMIT_ENABLED", "true")
    status, detail = form_apply.apply(page_with(), "note", PROFILE)
    assert status == "submitted", detail


def test_terms_box_stops_submission(page_with, monkeypatch):
    monkeypatch.setenv("SUBMIT_ENABLED", "true")
    box = '<label><input type="checkbox" id="gdpr" required> I agree to the privacy policy</label>'
    status, detail = form_apply.apply(page_with(box), "note", PROFILE)
    assert status == "needs_you" and "terms/consent" in detail
