from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from . import db, pipeline
from .config import settings

_scheduler: BackgroundScheduler | None = None


def _job():
    if not db.get_kv("paused", False):
        pipeline.run_daily()


def start() -> None:
    global _scheduler
    if _scheduler:
        return
    _scheduler = BackgroundScheduler(timezone=settings.timezone)
    _scheduler.add_job(_job, CronTrigger(hour=settings.daily_run_hour, minute=0), id="daily", replace_existing=True)
    _scheduler.start()


def next_run() -> str | None:
    if not _scheduler:
        return None
    j = _scheduler.get_job("daily")
    return j.next_run_time.isoformat() if j and j.next_run_time else None
