"""FastAPI app: REST API for the web UI + Twilio WhatsApp webhook."""
from __future__ import annotations

import os
import secrets
import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db, pipeline, policy, scheduler, scrapers, whatsapp
from .config import ROOT, load_profile, resume_file, save_profile, settings
from .resume import resume_text, save_upload

STATIC = ROOT / "app" / "static"
security = HTTPBasic(auto_error=False)


def auth(creds: HTTPBasicCredentials | None = Depends(security)):
    if not settings.ui_password:
        return
    ok = creds and secrets.compare_digest(creds.username, settings.ui_username) and \
        secrets.compare_digest(creds.password, settings.ui_password)
    if not ok:
        raise HTTPException(401, "Unauthorized", headers={"WWW-Authenticate": "Basic"})


@asynccontextmanager
async def lifespan(_app):
    db.init()
    if os.getenv("DISABLE_SCHEDULER") != "1":
        scheduler.start()
    yield


app = FastAPI(title="Job Application Agent", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", dependencies=[Depends(auth)])
def index():
    return FileResponse(STATIC / "index.html")


# ---------- dashboard ----------
@app.get("/api/status", dependencies=[Depends(auth)])
def status():
    s = db.one("""SELECT (SELECT COUNT(*) FROM jobs) jobs,
        (SELECT COUNT(*) FROM jobs WHERE score >= 1) matched,
        (SELECT COUNT(*) FROM applications WHERE status='submitted') submitted,
        (SELECT COUNT(*) FROM applications WHERE status='needs_you') needs_you""")
    return {**s, "submit_enabled": settings.submit_enabled, "paused": db.get_kv("paused", False),
            "submitted_today": pipeline.submitted_today(), "max_per_day": settings.max_per_day,
            "next_run": scheduler.next_run(), "has_resume": bool(resume_file()),
            "whatsapp": bool(settings.twilio["sid"] and settings.twilio["owner"]),
            "events": db.rows("SELECT * FROM events ORDER BY id DESC LIMIT 15")}


@app.post("/api/run", dependencies=[Depends(auth)])
def run_now():
    threading.Thread(target=pipeline.run_daily, daemon=True).start()
    return {"ok": True, "message": "Run started: scraping and shortlisting. Nothing is submitted until you approve."}


@app.post("/api/pause", dependencies=[Depends(auth)])
def pause(paused: bool = Form(...)):
    db.set_kv("paused", paused)
    return {"paused": paused}


# ---------- batches ----------
@app.get("/api/batch", dependencies=[Depends(auth)])
def get_batch(batch_id: int | None = None):
    b = db.one("SELECT * FROM batches WHERE id=?", (batch_id,)) if batch_id else pipeline.current_batch()
    if not b:
        return {"batch": None, "items": []}
    return {"batch": b, "items": pipeline.batch_items(b["id"])}


@app.get("/api/batches", dependencies=[Depends(auth)])
def list_batches():
    return db.rows("""SELECT b.*, (SELECT COUNT(*) FROM applications WHERE batch_id=b.id) n
                      FROM batches b ORDER BY id DESC LIMIT 30""")


class NoteIn(BaseModel):
    note: str


@app.put("/api/applications/{app_id}/note", dependencies=[Depends(auth)])
def edit_note(app_id: int, body: NoteIn):
    a = db.one("SELECT a.*, b.status bstatus FROM applications a JOIN batches b ON b.id=a.batch_id WHERE a.id=?", (app_id,))
    if not a or a["bstatus"] != "pending":
        raise HTTPException(400, "Only notes in a pending batch can be edited")
    db.execute("UPDATE applications SET note=? WHERE id=?", (body.note, app_id))
    return {"ok": True}


class ApproveIn(BaseModel):
    positions: list[int] | None = None


@app.post("/api/batches/{batch_id}/approve", dependencies=[Depends(auth)])
def approve(batch_id: int, body: ApproveIn):
    return {"message": pipeline.approve(batch_id, body.positions or None)}


@app.post("/api/batches/{batch_id}/reject", dependencies=[Depends(auth)])
def reject(batch_id: int):
    return {"message": pipeline.reject(batch_id)}


# ---------- jobs ----------
@app.get("/api/jobs", dependencies=[Depends(auth)])
def jobs(q: str = "", min_score: float = 0, limit: int = 200):
    like = f"%{q}%"
    return db.rows("""SELECT id, source, company, title, location, url, apply_method, apply_email, score, score_reasons, status
                      FROM jobs WHERE (title LIKE ? OR company LIKE ?) AND COALESCE(score,0) >= ?
                      ORDER BY score DESC NULLS LAST, id DESC LIMIT ?""", (like, like, min_score, limit))


class ManualJob(BaseModel):
    title: str
    company: str
    url: str = ""
    apply_email: str = ""
    location: str = ""
    description: str = ""


@app.post("/api/jobs", dependencies=[Depends(auth)])
def add_job(j: ManualJob):
    job = {"source": "manual", "external_id": f"manual:{db.now()}:{secrets.token_hex(3)}", **j.model_dump(),
           "apply_url": j.url, "apply_email": j.apply_email or None}
    scrapers.save_jobs([job])
    blocked = policy.is_blocked_url(j.url)
    return {"ok": True, "note": "Saved for tracking only - this site bans automated applications." if blocked else "Saved; it will be scored on the next run."}


@app.get("/api/applications", dependencies=[Depends(auth)])
def applications(status: str = ""):
    q = """SELECT a.id, a.batch_id, a.position, a.status, a.detail, a.submitted_at, j.title, j.company, j.url, j.apply_method
           FROM applications a JOIN jobs j ON j.id=a.job_id"""
    params = ()
    if status:
        q += " WHERE a.status=?"
        params = (status,)
    return db.rows(q + " ORDER BY a.id DESC LIMIT 300", params)


@app.post("/api/applications/{app_id}/done", dependencies=[Depends(auth)])
def mark_done(app_id: int):
    """You finished a 'needs you' application by hand."""
    db.execute("UPDATE applications SET status='submitted', submitted_at=?, detail='Completed by you' WHERE id=?", (db.now(), app_id))
    return {"ok": True}


# ---------- profile & resume ----------
@app.get("/api/profile", dependencies=[Depends(auth)])
def get_profile():
    return {"profile": load_profile(), "resume_chars": len(resume_text()), "resume_file": resume_file().name if resume_file() else None}


@app.put("/api/profile", dependencies=[Depends(auth)])
def put_profile(profile: dict):
    save_profile(profile)
    db.execute("UPDATE jobs SET score=NULL WHERE status='new'")  # rescore with new preferences
    return {"ok": True}


@app.post("/api/resume", dependencies=[Depends(auth)])
async def upload_resume(file: UploadFile = File(...)):
    try:
        save_upload(file.filename or "resume.pdf", await file.read())
    except ValueError as e:
        raise HTTPException(400, str(e))
    db.execute("UPDATE jobs SET score=NULL WHERE status='new'")
    return {"ok": True, "chars": len(resume_text())}


# ---------- WhatsApp (Twilio) ----------
@app.post("/whatsapp/webhook")
async def whatsapp_webhook(request: Request):
    form = dict(await request.form())
    url = (settings.public_base_url + request.url.path) if settings.public_base_url else str(request.url)
    if not whatsapp.valid_signature(url, form, request.headers.get("X-Twilio-Signature", "")):
        raise HTTPException(403, "Bad signature")
    if not whatsapp.is_owner(form.get("From", "")):
        db.log("whatsapp_denied", f"message from unknown number {form.get('From')}")
        return Response("<Response/>", media_type="application/xml")
    reply = whatsapp.handle(form.get("Body", ""))
    from xml.sax.saxutils import escape
    return Response(f"<Response><Message>{escape(reply[:1600])}</Message></Response>", media_type="application/xml")
