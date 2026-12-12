"""Score jobs against the resume: TF-IDF cosine similarity + keyword and filter rules.

Pure Python so it runs anywhere; Claude can optionally re-rank the top results (see llm.py).
"""
from __future__ import annotations

import math
import re
from collections import Counter

STOP = set("""a an and are as at be but by for from has have in into is it its of on or our that the their
this to was we will with you your they them who what when where which while about across after all also
am any been being both can could did do does done each etc few more most must need new not now off only
other over per same should so some such than then there these those through under up us use using very
via were work working would year years role team teams company job candidate experience strong ability""".split())

TOKEN = re.compile(r"[a-zA-Z][a-zA-Z0-9+#.\-]{1,30}")


def tokens(text: str) -> list[str]:
    out = []
    for t in TOKEN.findall((text or "").lower()):
        t = t.strip(".-")
        if len(t) > 1 and t not in STOP:
            out.append(t)
    return out


def tfidf_vectors(docs: list[list[str]]) -> list[dict[str, float]]:
    n = len(docs)
    df = Counter()
    for d in docs:
        df.update(set(d))
    vecs = []
    for d in docs:
        tf = Counter(d)
        total = sum(tf.values()) or 1
        v = {t: (c / total) * (math.log((1 + n) / (1 + df[t])) + 1) for t, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1
        vecs.append({t: x / norm for t, x in v.items()})
    return vecs


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(t, 0.0) for t, x in a.items())


def passes_filters(job: dict, search: dict) -> tuple[bool, str]:
    title = (job.get("title") or "").lower()
    loc = (job.get("location") or "").lower()
    for bad in search.get("exclude", []) or []:
        if bad.lower() in title:
            return False, f"title contains excluded word '{bad}'"
    titles = [t.lower() for t in (search.get("titles") or [])]
    if titles and not any(all(w in title for w in t.split()) for t in titles):
        return False, "title does not match your target titles"
    locs = [l.lower() for l in (search.get("locations") or [])]
    if locs and loc and not any(l in loc for l in locs):
        return False, f"location '{job.get('location')}' not in your list"
    return True, ""


def score_jobs(jobs: list[dict], resume: str, search: dict) -> list[dict]:
    """Return jobs with 'score' (0-100) and 'score_reasons'. Filtered-out jobs get score 0."""
    if not jobs:
        return []
    docs = [tokens(resume)] + [tokens(f"{j.get('title','')} {j.get('title','')} {j.get('description','')}") for j in jobs]
    vecs = tfidf_vectors(docs)
    rvec, resume_set = vecs[0], set(docs[0])
    must = [m.lower() for m in (search.get("must_have") or [])]
    out = []
    for j, v, toks in zip(jobs, vecs[1:], docs[1:]):
        ok, why = passes_filters(j, search)
        if not ok:
            out.append({**j, "score": 0.0, "score_reasons": why})
            continue
        sim = cosine(rvec, v)                          # usually 0.05 - 0.45
        jset = set(toks)
        hits = [m for m in must if m in jset or m in (j.get("description") or "").lower()]
        must_ratio = len(hits) / len(must) if must else 0.5
        # skills the job mentions that your resume also mentions (rough overlap)
        overlap = sorted((jset & resume_set), key=lambda t: -v.get(t, 0))[:8]
        score = min(100.0, 100 * (0.6 * min(sim / 0.35, 1.0) + 0.4 * must_ratio))
        reasons = f"similarity {sim:.2f}; keywords matched: {', '.join(hits) or 'none'}; shared terms: {', '.join(overlap)}"
        out.append({**j, "score": round(score, 1), "score_reasons": reasons})
    return out
