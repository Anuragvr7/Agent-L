"""Optional Claude integration: re-rank shortlisted jobs and write tailored notes.

Credentials: `ant auth login` (picked up automatically) or ANTHROPIC_API_KEY.
If Claude is unavailable, callers fall back to the local scorer and a template note.
"""
from __future__ import annotations

import json
import logging

from .config import settings

log = logging.getLogger(__name__)
_client = None

RANK_SCHEMA = {
    "type": "object",
    "properties": {
        "fit_score": {"type": "integer", "description": "0-100 fit of the candidate for this job"},
        "reasons": {"type": "string", "description": "One or two sentences on why"},
        "red_flags": {"type": "string", "description": "Hard blockers (visa, years, clearance) or empty"},
    },
    "required": ["fit_score", "reasons", "red_flags"],
    "additionalProperties": False,
}


def available() -> bool:
    if not settings.use_llm:
        return False
    global _client
    if _client is None:
        try:
            import anthropic
            _client = anthropic.Anthropic()
        except Exception as e:  # no credentials configured
            log.info("Claude disabled: %s", e)
            return False
    return True


def _create(**kwargs):
    """Messages call with server-side refusal fallback enabled."""
    resp = _client.beta.messages.create(
        model=settings.claude_model,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "medium", **kwargs.pop("output_config", {})},
        **kwargs,
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("Claude declined this request")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError("Claude response was cut off")
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def rank(job: dict, resume: str) -> dict | None:
    if not available():
        return None
    try:
        text = _create(
            max_tokens=4000,
            system="You assess job fit for a candidate. Be calibrated and honest; do not inflate scores.",
            output_config={"format": {"type": "json_schema", "schema": RANK_SCHEMA}},
            messages=[{"role": "user", "content": (
                f"<resume>\n{resume}\n</resume>\n\n<job>\nTitle: {job.get('title')}\nCompany: {job.get('company')}\n"
                f"Location: {job.get('location')}\n\n{job.get('description','')}\n</job>\n\n"
                "Rate how well the candidate fits this job."
            )}],
        )
        return json.loads(text)
    except Exception as e:
        log.warning("rank failed: %s", e)
        return None


def write_note(job: dict, resume: str, profile: dict) -> str | None:
    if not available():
        return None
    notes = profile.get("notes", {}) or {}
    cand = profile.get("candidate", {}) or {}
    try:
        return _create(
            max_tokens=8000,
            system=(
                "You write short, specific application notes (cover notes) for a job seeker. "
                "Use only facts present in the resume; never invent experience, numbers or skills. "
                "No placeholders, no subject line, no markdown. Plain text only."
            ),
            messages=[{"role": "user", "content": (
                f"<resume>\n{resume}\n</resume>\n\n<candidate_pitch>{cand.get('pitch','')}</candidate_pitch>\n\n"
                f"<job>\nTitle: {job.get('title')}\nCompany: {job.get('company')}\n\n{(job.get('description') or '')[:12000]}\n</job>\n\n"
                f"Write a note of at most {notes.get('max_words', 160)} words, tone: {notes.get('tone', 'warm, concise')}. "
                f"Open with a greeting to the {job.get('company')} hiring team, connect 2-3 concrete resume points to "
                f"the job's needs, and end with this signature exactly:\n{notes.get('signature', cand.get('first_name', ''))}"
            )}],
        )
    except Exception as e:
        log.warning("write_note failed: %s", e)
        return None
