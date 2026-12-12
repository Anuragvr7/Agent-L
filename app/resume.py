"""Extract plain text from the uploaded resume (PDF, DOCX or TXT)."""
from __future__ import annotations

from pathlib import Path

from .config import DATA_DIR, resume_file

CACHE = DATA_DIR / "resume.txt.cache"


def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader
        return "\n".join((p.extract_text() or "") for p in PdfReader(str(path)).pages)
    if suffix == ".docx":
        import docx
        return "\n".join(p.text for p in docx.Document(str(path)).paragraphs)
    return path.read_text(encoding="utf-8", errors="ignore")


def save_upload(filename: str, data: bytes) -> Path:
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext not in {"pdf", "docx", "txt"}:
        raise ValueError("Resume must be a .pdf, .docx or .txt file")
    for old in ("pdf", "docx", "txt"):
        (DATA_DIR / f"resume.{old}").unlink(missing_ok=True)
    path = DATA_DIR / f"resume.{ext}"
    path.write_bytes(data)
    CACHE.write_text(extract_text(path), encoding="utf-8")
    return path


def resume_text() -> str:
    if CACHE.exists():
        return CACHE.read_text(encoding="utf-8")
    p = resume_file()
    if not p:
        return ""
    text = extract_text(p)
    CACHE.write_text(text, encoding="utf-8")
    return text
