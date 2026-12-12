"""Apply by email over SMTP with the resume attached."""
from __future__ import annotations

import mimetypes
import smtplib
from email.message import EmailMessage

from .. import policy
from ..config import resume_file, settings


def build_message(job: dict, note: str, profile: dict) -> EmailMessage:
    cand = profile.get("candidate", {}) or {}
    smtp = settings.smtp
    msg = EmailMessage()
    msg["From"] = smtp["from"] or cand.get("email")
    msg["To"] = job["apply_email"]
    if cand.get("email") and cand.get("email") != msg["From"]:
        msg["Reply-To"] = cand["email"]
    name = f"{cand.get('first_name', '')} {cand.get('last_name', '')}".strip()
    msg["Subject"] = f"Application: {job.get('title')} - {name}"
    links = "\n".join(x for x in (cand.get("github"), cand.get("portfolio"), cand.get("linkedin")) if x)
    msg.set_content(note + (f"\n\n{links}" if links else "") + (f"\n{cand.get('phone')}" if cand.get("phone") else ""))
    rf = resume_file()
    if rf:
        ctype = mimetypes.guess_type(rf.name)[0] or "application/octet-stream"
        maintype, subtype = ctype.split("/", 1)
        msg.add_attachment(rf.read_bytes(), maintype=maintype, subtype=subtype,
                           filename=f"{name.replace(' ', '_') or 'resume'}_Resume{rf.suffix}")
    return msg


def apply(job: dict, note: str, profile: dict) -> tuple[str, str]:
    to = job.get("apply_email")
    if not to or policy.is_blocked_email(to):
        return "needs_you", "No usable application email"
    if not resume_file():
        return "needs_you", "Upload your resume first"
    msg = build_message(job, note, profile)
    if not settings.submit_enabled:
        return "dry_run_ok", f"Dry run: email to {to} is ready (SUBMIT_ENABLED=false)"
    s = settings.smtp
    if not (s["host"] and s["username"] and s["password"]):
        return "needs_you", "SMTP is not configured in .env"
    with smtplib.SMTP(s["host"], s["port"], timeout=60) as server:
        server.starttls()
        server.login(s["username"], s["password"])
        server.send_message(msg)
    return "submitted", f"Emailed {to}"
