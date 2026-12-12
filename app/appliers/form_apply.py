"""Fill simple Greenhouse / Lever application forms with Playwright.

What it fills: name, email, phone, location, current company, links, resume upload, cover note.
What it never does: tick terms/consent/certification boxes, create accounts, solve CAPTCHAs,
or guess answers to custom questions. If any of those are required, it stops and reports
'needs_you' with the link so you can finish by hand.
"""
from __future__ import annotations

import re

from .. import policy
from ..config import resume_file, settings

FIELD_MAP = [
    # (regex over id/name/label/autocomplete, candidate key)
    (r"first.?name|given.?name", "first_name"),
    (r"last.?name|family.?name|surname", "last_name"),
    (r"^name$|full.?name|^applicant.?name", "full_name"),
    (r"e-?mail", "email"),
    (r"phone|mobile", "phone"),
    (r"current.?company|^org$|employer", "current_company"),
    (r"linkedin", "linkedin"),
    (r"github", "github"),
    (r"portfolio|website|personal.?site|urls\[other\]", "portfolio"),
    (r"^location$|candidate.?location|city", "location"),
]
NOTE_FIELD = re.compile(r"cover.?letter|comments|additional.?info|message|why.*(interested|join)", re.I)

# JS that lists the form's visible controls with their label text.
SCAN_JS = r"""
() => {
  const out = [];
  const labelOf = (el) => {
    let t = '';
    if (el.id) { const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`); if (l) t = l.innerText; }
    if (!t) { const l = el.closest('label'); if (l) t = l.innerText; }
    if (!t) { const f = el.closest('.field, .application-question, .select__container, fieldset, li, div'); if (f) t = f.innerText.slice(0, 300); }
    return (t || el.getAttribute('aria-label') || el.placeholder || '').trim();
  };
  document.querySelectorAll('input, textarea, select').forEach((el, i) => {
    const type = (el.type || el.tagName).toLowerCase();
    if (['hidden','submit','button'].includes(type)) return;
    const r = el.getBoundingClientRect();
    const visible = (r.width > 0 && r.height > 0) || type === 'file';
    if (!visible) return;
    el.setAttribute('data-agent-idx', String(i));
    out.push({
      idx: i, type, tag: el.tagName.toLowerCase(), id: el.id || '', name: el.name || '',
      label: labelOf(el), required: el.required || el.getAttribute('aria-required') === 'true'
             || /\*\s*$/.test(labelOf(el).split('\n')[0] || ''),
      value: type === 'checkbox' || type === 'radio' ? (el.checked ? 'on' : '') : (el.value || ''),
      autocomplete: el.autocomplete || ''
    });
  });
  return out;
}
"""


def _cand(profile: dict) -> dict:
    c = dict(profile.get("candidate", {}) or {})
    c["full_name"] = f"{c.get('first_name', '')} {c.get('last_name', '')}".strip()
    return c


def match_field(field: dict) -> str | None:
    label = field["label"].split("\n")[0].lower().strip(" *✱")
    candidates = [field["id"].lower(), field["name"].lower(), field["autocomplete"].lower(), label]
    for pattern, key in FIELD_MAP:
        if any(c and re.search(pattern, c) for c in candidates):
            return key
    return None


def plan_form(fields: list[dict], profile: dict, note: str) -> dict:
    """Pure function: decide what to fill and what blocks submission. Unit-tested."""
    cand = _cand(profile)
    fills, blockers, upload_idx = [], [], None
    for f in fields:
        label = f["label"]
        if f["type"] == "file":
            if upload_idx is None and re.search(r"resume|cv", (label + f["id"] + f["name"]), re.I):
                upload_idx = f["idx"]
            elif f["required"] and upload_idx != f["idx"]:
                blockers.append(f"required file upload: {label[:60]}")
            continue
        if f["type"] in ("checkbox", "radio"):
            if policy.is_consent_label(label):
                if f["required"]:
                    blockers.append(f"terms/consent box left for you: {label[:80]}")
            elif f["required"] and not f["value"]:
                blockers.append(f"required choice: {label[:80]}")
            continue
        if f["type"] == "password" or policy.needs_account(label):
            blockers.append("account sign-up / login required")
            continue
        if f["value"]:
            continue
        key = match_field(f)
        if key and cand.get(key):
            fills.append((f["idx"], cand[key]))
        elif f["tag"] == "textarea" and NOTE_FIELD.search(label + f["id"] + f["name"]):
            fills.append((f["idx"], note))
        elif f["required"]:
            if f["tag"] == "select" or f["type"] in ("text", "textarea", "number", "email", "tel", "url", "select-one"):
                blockers.append(f"custom question: {label.splitlines()[0][:80] if label else f['name']}")
    if upload_idx is None:
        blockers.append("no resume upload field found")
    return {"fills": fills, "upload_idx": upload_idx, "blockers": sorted(set(blockers))}


def _browser(p):
    kw = {"headless": settings.headless}
    if settings.chromium_path:
        kw["executable_path"] = settings.chromium_path
    return p.chromium.launch(**kw)


def apply(job: dict, note: str, profile: dict) -> tuple[str, str]:
    from playwright.sync_api import sync_playwright

    url = job.get("apply_url") or job.get("url")
    if policy.is_blocked_url(url):
        return "needs_you", "Blocked site"
    rf = resume_file()
    if not rf:
        return "needs_you", "Upload your resume first"
    with sync_playwright() as p:
        browser = _browser(p)
        try:
            page = browser.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)
            # Greenhouse job pages sometimes put the form behind an "Apply" button.
            for sel in ("button:has-text('Apply')", "a:has-text('Apply for this job')"):
                if page.locator("input[type=file]").count() == 0 and page.locator(sel).count():
                    page.locator(sel).first.click()
                    page.wait_for_timeout(1500)
            html = page.content().lower()
            if any(k in html for k in ("g-recaptcha\" data-size=\"normal", "hcaptcha.com/1/api", "cf-turnstile")):
                return "needs_you", f"CAPTCHA on the form - finish it yourself: {url}"
            fields = page.evaluate(SCAN_JS)
            plan = plan_form(fields, profile, note)
            for idx, value in plan["fills"]:
                el = page.locator(f"[data-agent-idx='{idx}']")
                if el.evaluate("e => e.tagName.toLowerCase()") == "select":
                    try:
                        el.select_option(label=value)
                    except Exception:
                        pass
                else:
                    el.fill(str(value))
            if plan["upload_idx"] is not None:
                page.locator(f"[data-agent-idx='{plan['upload_idx']}']").set_input_files(str(rf))
                page.wait_for_timeout(1500)
            if plan["blockers"]:
                return "needs_you", "Pre-filled check stopped: " + "; ".join(plan["blockers"]) + f". Finish here: {url}"
            if not settings.submit_enabled:
                return "dry_run_ok", f"Dry run: form is complete and ready ({len(plan['fills'])} fields + resume)"
            submit = page.locator("button[type=submit], input[type=submit], button:has-text('Submit application')").first
            submit.click()
            page.wait_for_timeout(6000)
            body = page.inner_text("body").lower()
            if any(k in body for k in ("thank you", "application has been received", "application submitted", "thanks for applying")):
                return "submitted", f"Form submitted on {job.get('apply_method')}"
            return "needs_you", f"Clicked submit but saw no confirmation - please check: {url}"
        finally:
            browser.close()
