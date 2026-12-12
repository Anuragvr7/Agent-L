"""Dispatch an approved application to the right channel.

Every applier returns (status, detail) where status is one of:
  submitted   - sent / form submitted
  dry_run_ok  - SUBMIT_ENABLED=false and everything was ready
  needs_you   - stopped on purpose (terms/consent box, account sign-up, CAPTCHA, custom question)
  failed      - an error happened
"""
from __future__ import annotations

from .. import policy


def apply(job: dict, note: str, profile: dict) -> tuple[str, str]:
    for u in (job.get("url"), job.get("apply_url")):
        if policy.is_blocked_url(u):
            return "needs_you", "This site bans automated applications (LinkedIn/Naukri). Apply yourself: " + (u or "")
    method = job.get("apply_method")
    if method == "email":
        from .email_apply import apply as f
    elif method in ("greenhouse", "lever"):
        from .form_apply import apply as f
    else:
        return "needs_you", f"No automatic channel for this job. Apply here: {job.get('apply_url') or job.get('url')}"
    try:
        return f(job, note, profile)
    except Exception as e:
        return "failed", f"{type(e).__name__}: {e}"
