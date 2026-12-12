"""Tailored application notes: Claude when available, otherwise a keyword-aware template."""
from __future__ import annotations

from . import llm
from .matcher import tokens


def template_note(job: dict, resume: str, profile: dict) -> str:
    cand = profile.get("candidate", {}) or {}
    notes = profile.get("notes", {}) or {}
    must = [m for m in (profile.get("search", {}).get("must_have") or [])]
    jd = (job.get("description") or "").lower()
    rset = set(tokens(resume))
    matched = [m for m in must if m.lower() in jd and m.lower() in rset][:4]
    skills = ", ".join(matched) if matched else "the core skills listed in the role"
    pitch = cand.get("pitch") or "I have hands-on experience that lines up closely with this role."
    sig = notes.get("signature") or f"Best regards,\n{cand.get('first_name','')} {cand.get('last_name','')}".strip()
    return (
        f"Hello {job.get('company') or ''} hiring team,\n\n"
        f"I'd like to apply for the {job.get('title')} role. {pitch} "
        f"The position's focus on {skills} matches work I've done, and I'd be glad to bring that to your team.\n\n"
        f"My resume is attached. Thank you for your time and consideration.\n\n{sig}"
    )


def write(job: dict, resume: str, profile: dict) -> str:
    return llm.write_note(job, resume, profile) or template_note(job, resume, profile)
