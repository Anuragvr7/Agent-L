"""Settings (from .env) and the candidate profile (from config/profile.yaml)."""
from __future__ import annotations

import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATA_DIR = Path(os.getenv("DATA_DIR", ROOT / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
PROFILE_PATH = ROOT / "config" / "profile.yaml"
PROFILE_EXAMPLE = ROOT / "config" / "profile.example.yaml"


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None or v == "":
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "") or default)
    except ValueError:
        return default


class Settings:
    """Read lazily so tests can tweak os.environ."""

    @property
    def submit_enabled(self) -> bool: return _bool("SUBMIT_ENABLED", False)
    @property
    def max_per_day(self) -> int: return _int("MAX_APPLICATIONS_PER_DAY", 15)
    @property
    def submit_delay(self) -> int: return _int("SUBMIT_DELAY_SECONDS", 45)
    @property
    def daily_run_hour(self) -> int: return _int("DAILY_RUN_HOUR", 8)
    @property
    def timezone(self) -> str: return os.getenv("TIMEZONE", "UTC")
    @property
    def use_llm(self) -> bool: return _bool("USE_LLM", True)
    @property
    def claude_model(self) -> str: return os.getenv("CLAUDE_MODEL", "claude-opus-5-5")
    @property
    def ui_username(self) -> str: return os.getenv("UI_USERNAME", "")
    @property
    def ui_password(self) -> str: return os.getenv("UI_PASSWORD", "")
    @property
    def public_base_url(self) -> str: return os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
    @property
    def smtp(self) -> dict:
        return {
            "host": os.getenv("SMTP_HOST", ""),
            "port": _int("SMTP_PORT", 587),
            "username": os.getenv("SMTP_USERNAME", ""),
            "password": os.getenv("SMTP_PASSWORD", ""),
            "from": os.getenv("SMTP_FROM", "") or os.getenv("SMTP_USERNAME", ""),
        }
    @property
    def twilio(self) -> dict:
        return {
            "sid": os.getenv("TWILIO_ACCOUNT_SID", ""),
            "token": os.getenv("TWILIO_AUTH_TOKEN", ""),
            "from": os.getenv("TWILIO_WHATSAPP_FROM", ""),
            "owner": os.getenv("WHATSAPP_OWNER", ""),
            "validate": _bool("TWILIO_VALIDATE_SIGNATURE", True),
        }
    @property
    def headless(self) -> bool: return _bool("HEADLESS", True)
    @property
    def chromium_path(self) -> str: return os.getenv("CHROMIUM_PATH", "")


settings = Settings()


def load_profile() -> dict:
    path = PROFILE_PATH if PROFILE_PATH.exists() else PROFILE_EXAMPLE
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def save_profile(profile: dict) -> None:
    with open(PROFILE_PATH, "w", encoding="utf-8") as f:
        yaml.safe_dump(profile, f, sort_keys=False, allow_unicode=True)


def resume_file() -> Path | None:
    for ext in ("pdf", "docx", "txt"):
        p = DATA_DIR / f"resume.{ext}"
        if p.exists():
            return p
    return None
