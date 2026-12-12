from app import db, pipeline, whatsapp
from app.scrapers import save_jobs


def make_batch(n=3):
    save_jobs([{"source": "t", "external_id": str(i), "company": f"Co{i}", "title": "Backend Engineer",
                "url": f"https://example.com/{i}", "apply_email": f"hr@co{i}.com", "description": "python"} for i in range(n)])
    bid = db.execute("INSERT INTO batches(day) VALUES (?)", (db.today(),))
    for pos, j in enumerate(db.rows("SELECT * FROM jobs ORDER BY id"), 1):
        db.execute("UPDATE jobs SET score=80 WHERE id=?", (j["id"],))
        db.execute("INSERT INTO applications(job_id,batch_id,position,note) VALUES (?,?,?,?)", (j["id"], bid, pos, "hi"))
    return bid


def test_unapproved_batch_never_submits():
    bid = make_batch()
    assert pipeline.submit_batch(bid) == {"error": "batch is not approved"}
    assert db.one("SELECT COUNT(*) n FROM applications WHERE status='drafted'")["n"] == 3


def test_partial_approval_skips_the_rest():
    bid = make_batch()
    pipeline.approve(bid, [1, 3], start=False)
    st = {a["position"]: a["status"] for a in pipeline.batch_items(bid)}
    assert st == {1: "approved", 2: "skipped", 3: "approved"}
    counts = pipeline.submit_batch(bid)  # dry run: no resume uploaded -> needs_you, nothing sent
    assert sum(counts.values()) == 2
    assert db.one("SELECT status FROM batches WHERE id=?", (bid,))["status"] == "done"


def test_whatsapp_commands():
    assert "No batch" in whatsapp.handle("batch")
    bid = make_batch()
    assert f"Batch #{bid}" in whatsapp.handle("batch")
    whatsapp.handle("skip 2")
    assert "Co1" in whatsapp.handle("note 2") or "hi" in whatsapp.handle("note 2")
    assert "rejected" in whatsapp.handle("reject")
    assert "no longer pending" in whatsapp.handle("approve") or "No pending" in whatsapp.handle("approve")
    assert "Mode: DRY RUN" in whatsapp.handle("status")


def test_owner_check(monkeypatch):
    monkeypatch.setenv("WHATSAPP_OWNER", "whatsapp:+919876543210")
    assert whatsapp.is_owner("whatsapp:+919876543210")
    assert not whatsapp.is_owner("whatsapp:+15550000000")
