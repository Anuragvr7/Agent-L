from app import policy
from app.scrapers import decide_method, find_apply_email


def test_blocked_sites():
    assert policy.is_blocked_url("https://www.linkedin.com/jobs/view/123")
    assert policy.is_blocked_url("https://www.naukri.com/job-listings-x")
    assert policy.is_blocked_url("lnkd.in/abc")
    assert not policy.is_blocked_url("https://boards.greenhouse.io/acme/jobs/1")
    assert not policy.is_blocked_url("https://notlinkedin.com/x")
    assert policy.is_blocked_email("jobs@naukri.com")


def test_consent_labels_are_never_ours():
    for label in ["I agree to the Terms of Service", "I certify that the information is true",
                  "I consent to the processing of my data (GDPR)", "Acknowledge privacy policy *"]:
        assert policy.is_consent_label(label), label
    assert not policy.is_consent_label("Are you willing to relocate?")


def test_linkedin_jobs_are_manual_only():
    assert decide_method({"url": "https://linkedin.com/jobs/1", "apply_email": "a@b.com"}) == "manual"
    assert decide_method({"apply_url": "https://boards.greenhouse.io/x/jobs/1"}) == "greenhouse"
    assert decide_method({"apply_url": "https://jobs.lever.co/x/1/apply"}) == "lever"
    assert decide_method({"url": "https://example.com/j", "apply_email": "hr@example.com"}) == "email"


def test_find_apply_email():
    assert find_apply_email("To apply, send your resume to careers@acme.io.") == "careers@acme.io"
    assert find_apply_email("Questions? privacy@acme.io") is None
