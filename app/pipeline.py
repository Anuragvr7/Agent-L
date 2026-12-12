"""The daily loop: scrape -> score -> shortlist -> draft notes -> batch waiting for YOUR approval -> submit."""
from __future__ import annotations

import threading
import time

from . import appliers, db, llm, notes, scrapers
from .config import load_profile, settings
from .matcher import score_jobs
from .resume import resume_text

_lock = threading.Lock()
notify = None  # set by whatsapp module: callable(str) -> None


def _notify(msg: str) -> None:
    db.log("notify", msg)
    if notify:
        try:
            notify(msg)
        except Exception as e:
            db.log("notify_error", str(e))


def score_new_jobs(profile: dict, resume: str) -> int:
    jobs = db.rows("SELECT * FROM jobs WHERE score IS NULL")
    scored = score_jobs(jobs, resume, profile.get("search", {}) or {})
    with db.tx() as c:
        for j in scored:
            c.execute("UPDATE jobs SET score=?, score_reasons=? WHERE id=?", (j["score"], j["score_reasons"], j["id"]))
    return len(scored)


def build_batch(profile: dict, resume: str) -> int | None:
    """Pick today's shortlist, draft notes and create a pending batch. Returns batch id."""
    search = profile.get("search", {}) or {}
    existing = db.one("SELECT * FROM batches WHERE day=? AND status='pending'", (db.today(),))
    size = min(int(search.get("shortlist_size", 15)), settings.max_per_day)
    candidates = db.rows(
        """SELECT * FROM jobs WHERE status='new' AND score >= ? AND id NOT IN (SELECT job_id FROM applications)
           ORDER BY score DESC LIMIT ?""",
        (float(search.get("min_score", 35)), size * 2),
    )
    if not candidates:
        return existing["id"] if existing else None
    # Optional Claude re-rank of the top candidates
    if llm.available():
        for j in candidates:
            r = llm.rank(j, resume)
            if r:
                j["score"] = round(0.4 * j["score"] + 0.6 * r["fit_score"], 1)
                j["score_reasons"] = f"Claude: {r['reasons']}" + (f" Red flags: {r['red_flags']}" if r["red_flags"] else "")
                db.execute("UPDATE jobs SET score=?, score_reasons=? WHERE id=?", (j["score"], j["score_reasons"], j["id"]))
        candidates.sort(key=lambda j: -j["score"])
    batch_id = existing["id"] if existing else db.execute("INSERT INTO batches(day) VALUES (?)", (db.today(),))
    pos = (db.one("SELECT MAX(position) m FROM applications WHERE batch_id=?", (batch_id,)) or {}).get("m") or 0
    room = size - pos
    for j in candidates[:max(room, 0)]:
        pos += 1
        note = notes.write(j, resume, profile)
        db.execute("INSERT INTO applications(job_id, batch_id, position, note) VALUES (?,?,?,?)", (j["id"], batch_id, pos, note))
        db.execute("UPDATE jobs SET status='shortlisted' WHERE id=?", (j["id"],))
    return batch_id


def run_daily() -> dict:
    """Scrape + shortlist. NEVER submits: submission only follows approval."""
    if not _lock.acquire(blocking=False):
        return {"error": "a run is already in progress"}
    try:
        if db.get_kv("paused", False):
            return {"error": "agent is paused"}
        profile = load_profile()
        resume = resume_text()
        if not resume:
            _notify("Upload your resume in the web UI before the agent can match jobs.")
            return {"error": "no resume uploaded"}
        scraped = scrapers.scrape_all(profile)
        scored = score_new_jobs(profile, resume)
        batch_id = build_batch(profile, resume)
        db.log("run", f"scraped={scraped} scored={scored} batch={batch_id}")
        if batch_id:
            _notify(batch_summary(batch_id))
        else:
            _notify("Daily run finished: no new jobs above your minimum score today.")
        return {"scraped": scraped, "scored": scored, "batch_id": batch_id}
    finally:
        _lock.release()


def batch_items(batch_id: int) -> list[dict]:
    return db.rows(
        """SELECT a.*, j.title, j.company, j.location, j.url, j.apply_url, j.apply_email, j.apply_method,
                  j.score, j.score_reasons, j.source, j.description
           FROM applications a JOIN jobs j ON j.id=a.job_id WHERE a.batch_id=? ORDER BY a.position""",
        (batch_id,),
    )


def current_batch() -> dict | None:
    return db.one("SELECT * FROM batches WHERE status IN ('pending','approved','submitting') ORDER BY id DESC LIMIT 1") \
        or db.one("SELECT * FROM batches ORDER BY id DESC LIMIT 1")


def batch_summary(batch_id: int) -> str:
    b = db.one("SELECT * FROM batches WHERE id=?", (batch_id,))
    items = batch_items(batch_id)
    lines = [f"Batch #{batch_id} ({b['day']}) - {b['status'].upper()} - {len(items)} jobs"]
    for a in items:
        mark = {"skipped": "✗", "submitted": "✓", "needs_you": "!", "failed": "⚠", "dry_run_ok": "○"}.get(a["status"], "•")
        lines.append(f"{mark} {a['position']}. {a['title']} @ {a['company']} [{a['score']:.0f}] via {a['apply_method']}")
    if b["status"] == "pending":
        lines.append("\nReply: 'approve' (all), 'approve 1 3', 'skip 2', 'note 1', or 'reject'.")
    return "\n".join(lines)


def set_items(batch_id: int, positions: list[int] | None, status: str) -> int:
    q = "UPDATE applications SET status=? WHERE batch_id=? AND status IN ('drafted','approved','skipped')"
    params: list = [status, batch_id]
    if positions:
        q += f" AND position IN ({','.join('?' * len(positions))})"
        params += positions
    with db.tx() as c:
        return c.execute(q, params).rowcount


def approve(batch_id: int, positions: list[int] | None = None, start: bool = True) -> str:
    """Approve all drafted items (or only the given positions; others become skipped) and start submitting."""
    b = db.one("SELECT * FROM batches WHERE id=?", (batch_id,))
    if not b or b["status"] != "pending":
        return "No pending batch to approve."
    if positions:
        set_items(batch_id, None, "skipped")
        set_items(batch_id, positions, "approved")
    else:
        with db.tx() as c:
            c.execute("UPDATE applications SET status='approved' WHERE batch_id=? AND status='drafted'", (batch_id,))
    db.execute("UPDATE batches SET status='approved', decided_at=? WHERE id=?", (db.now(), batch_id))
    n = db.one("SELECT COUNT(*) n FROM applications WHERE batch_id=? AND status='approved'", (batch_id,))["n"]
    if start:
        threading.Thread(target=submit_batch, args=(batch_id,), daemon=True).start()
    mode = "LIVE" if settings.submit_enabled else "DRY RUN (SUBMIT_ENABLED=false)"
    return f"Approved {n} application(s) in batch #{batch_id}. Submitting now - {mode}."


def reject(batch_id: int) -> str:
    set_items(batch_id, None, "skipped")
    db.execute("UPDATE batches SET status='rejected', decided_at=? WHERE id=?", (db.now(), batch_id))
    with db.tx() as c:
        c.execute("UPDATE jobs SET status='ignored' WHERE id IN (SELECT job_id FROM applications WHERE batch_id=?)", (batch_id,))
    return f"Batch #{batch_id} rejected. Nothing will be sent."


def submitted_today() -> int:
    return db.one("SELECT COUNT(*) n FROM applications WHERE status='submitted' AND submitted_at LIKE ?", (db.today() + "%",))["n"]


def submit_batch(batch_id: int) -> dict:
    b = db.one("SELECT * FROM batches WHERE id=?", (batch_id,))
    if not b or b["status"] != "approved":  # the approval gate
        return {"error": "batch is not approved"}
    db.execute("UPDATE batches SET status='submitting' WHERE id=?", (batch_id,))
    profile = load_profile()
    counts: dict[str, int] = {}
    items = [a for a in batch_items(batch_id) if a["status"] == "approved"]
    for i, a in enumerate(items):
        if settings.submit_enabled and submitted_today() >= settings.max_per_day:
            db.execute("UPDATE applications SET status='needs_you', detail=? WHERE id=?",
                       ("Daily limit reached; approve again tomorrow or apply yourself.", a["id"]))
            counts["needs_you"] = counts.get("needs_you", 0) + 1
            continue
        status, detail = appliers.apply(a, a["note"], profile)
        db.execute("UPDATE applications SET status=?, detail=?, submitted_at=? WHERE id=?",
                   (status, detail, db.now() if status == "submitted" else None, a["id"]))
        if status == "submitted":
            db.execute("UPDATE jobs SET status='applied' WHERE id=?", (a["job_id"],))
        counts[status] = counts.get(status, 0) + 1
        db.log("apply", f"#{a['position']} {a['company']}: {status} - {detail}")
        if settings.submit_enabled and status == "submitted" and i < len(items) - 1:
            time.sleep(settings.submit_delay)
    db.execute("UPDATE batches SET status='done' WHERE id=?", (batch_id,))
    need = [a for a in batch_items(batch_id) if a["status"] == "needs_you"]
    msg = f"Batch #{batch_id} finished: " + ", ".join(f"{k}={v}" for k, v in counts.items())
    for a in need:
        msg += f"\n! {a['position']}. {a['company']}: {a['detail']}"
    _notify(msg)
    return counts
