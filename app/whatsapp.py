"""WhatsApp control via Twilio.

Twilio POSTs each incoming WhatsApp message to /whatsapp/webhook. Only WHATSAPP_OWNER may
command the agent, and requests are checked against Twilio's signature.
"""
from __future__ import annotations

import re
import threading

from . import db, pipeline
from .config import settings

HELP = """Job agent commands:
• status - today's numbers
• run - scrape + shortlist now (no submitting)
• batch - show the batch waiting for you
• note 3 - read the note for item 3
• approve - approve the whole batch and submit
• approve 1 4 5 - approve only these (others skipped)
• skip 2 3 - drop items from the batch
• reject - drop the whole batch
• needs - jobs waiting on you (terms boxes, sign-ups...)
• pause / resume - stop / restart the daily schedule
• help - this list"""


def send(body: str) -> None:
    t = settings.twilio
    if not (t["sid"] and t["token"] and t["from"] and t["owner"]):
        return
    from twilio.rest import Client
    client = Client(t["sid"], t["token"])
    for i in range(0, len(body), 1500):  # WhatsApp body limit is 1600 chars
        client.messages.create(from_=t["from"], to=t["owner"], body=body[i:i + 1500])


def numbers(text: str) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", text)]


def handle(text: str) -> str:
    """Run one command and return the reply text. Pure enough to unit-test."""
    text = (text or "").strip()
    cmd, _, rest = text.partition(" ")
    cmd = cmd.lower()
    batch = pipeline.current_batch()

    if cmd in ("help", "hi", "hello", "menu", "?"):
        return HELP
    if cmd == "status":
        s = db.one("""SELECT
            (SELECT COUNT(*) FROM jobs) jobs,
            (SELECT COUNT(*) FROM applications WHERE status='submitted') submitted,
            (SELECT COUNT(*) FROM applications WHERE status='needs_you') needs_you""")
        mode = "LIVE" if settings.submit_enabled else "DRY RUN"
        paused = " (paused)" if db.get_kv("paused", False) else ""
        b = f"\nCurrent batch #{batch['id']}: {batch['status']}" if batch else ""
        return (f"Mode: {mode}{paused}\nJobs tracked: {s['jobs']}\nSubmitted (all time): {s['submitted']}\n"
                f"Submitted today: {pipeline.submitted_today()}/{settings.max_per_day}\nNeeds you: {s['needs_you']}{b}")
    if cmd == "run":
        threading.Thread(target=pipeline.run_daily, daemon=True).start()
        return "Started a run. I'll message you the shortlist for approval when it's ready."
    if cmd == "pause":
        db.set_kv("paused", True)
        return "Paused. The daily run won't start until you send 'resume'."
    if cmd == "resume":
        db.set_kv("paused", False)
        return "Resumed."
    if cmd == "needs":
        items = db.rows("""SELECT a.position, a.batch_id, j.company, j.title, a.detail FROM applications a
                           JOIN jobs j ON j.id=a.job_id WHERE a.status='needs_you' ORDER BY a.id DESC LIMIT 10""")
        if not items:
            return "Nothing is waiting on you."
        return "\n\n".join(f"#{i['batch_id']}.{i['position']} {i['title']} @ {i['company']}\n{i['detail']}" for i in items)
    if not batch:
        return "No batch yet. Send 'run' to build one."
    if cmd == "batch":
        return pipeline.batch_summary(batch["id"])
    if cmd == "note":
        n = numbers(rest)
        if not n:
            return "Which one? e.g. 'note 2'"
        a = db.one("""SELECT a.note, j.title, j.company, j.url FROM applications a JOIN jobs j ON j.id=a.job_id
                      WHERE a.batch_id=? AND a.position=?""", (batch["id"], n[0]))
        return f"{a['title']} @ {a['company']}\n{a['url']}\n\n{a['note']}" if a else "No such item."
    if cmd in ("approve", "yes", "ok"):
        return pipeline.approve(batch["id"], numbers(rest) or None)
    if cmd in ("skip", "drop"):
        n = numbers(rest)
        if not n:
            return "Which ones? e.g. 'skip 2 5'"
        if batch["status"] != "pending":
            return "That batch is no longer pending."
        pipeline.set_items(batch["id"], n, "skipped")
        return pipeline.batch_summary(batch["id"])
    if cmd in ("reject", "no"):
        if batch["status"] != "pending":
            return "That batch is no longer pending."
        return pipeline.reject(batch["id"])
    return "Sorry, I didn't get that.\n\n" + HELP


def is_owner(sender: str) -> bool:
    owner = settings.twilio["owner"]
    norm = lambda s: re.sub(r"\D", "", s or "")
    return bool(owner) and norm(sender) == norm(owner)


def valid_signature(url: str, params: dict, signature: str) -> bool:
    t = settings.twilio
    if not t["validate"]:
        return True
    from twilio.request_validator import RequestValidator
    return RequestValidator(t["token"]).validate(url, params, signature or "")


pipeline.notify = send
