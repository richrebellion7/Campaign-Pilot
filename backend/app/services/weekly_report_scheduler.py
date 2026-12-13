"""
APScheduler weekly job generating idempotent reports for every agency client.

Role in the system : Runs automatically on `Settings.report_cron` in `Settings.timezone`.
Read this after    : backend/app/services/report_service.py
Key functions      : run_weekly_reports_for_all_clients, create_weekly_scheduler
Design notes       : Uses APScheduler CronTrigger so schedule and timezone live in config.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import Client
from app.db.session import session_scope
from app.logging_setup import get_logger
from app.memory.faiss_store import FaissStore
from app.services.report_service import generate_weekly_report_for_client

logger = get_logger(__name__)


def run_weekly_reports_for_all_clients(
    session: Session | None = None,
    week_start: date | None = None,
    store: FaissStore | None = None,
    settings: Settings | None = None,
    force: bool = False,
) -> list[dict[str, Any]]:
    """Generate weekly reports for every client in the database."""

    def _run(db: Session) -> list[dict[str, Any]]:
        clients = list(db.scalars(select(Client).order_by(Client.id)).all())
        results: list[dict[str, Any]] = []
        for client in clients:
            report, created, delivery = generate_weekly_report_for_client(
                db,
                client_id=client.id,
                week_start=week_start,
                store=store,
                settings=settings,
                force=force,
            )
            results.append(
                {
                    "client_id": client.id,
                    "report_id": report.id,
                    "created": created,
                    "delivery": delivery,
                }
            )
        return results

    if session is not None:
        return _run(session)

    with session_scope() as db:
        return _run(db)


def parse_cron_trigger(cron_expr: str, timezone: str) -> CronTrigger:
    """Convert a 5-field cron string (`min hour day month dow`) into an APScheduler trigger."""
    parts = cron_expr.strip().split()
    if len(parts) != 5:
        raise ValueError(f"Expected 5-field cron expression, got: {cron_expr!r}")
    minute, hour, day, month, day_of_week = parts
    return CronTrigger(
        minute=minute,
        hour=hour,
        day=day,
        month=month,
        day_of_week=day_of_week,
        timezone=timezone,
    )


def create_weekly_scheduler(settings: Settings | None = None) -> AsyncIOScheduler:
    """Build and configure the APScheduler instance for weekly client reporting."""
    cfg = settings or get_settings()
    scheduler = AsyncIOScheduler(timezone=cfg.timezone)
    trigger = parse_cron_trigger(cfg.report_cron, cfg.timezone)

    def _job() -> None:
        summary = run_weekly_reports_for_all_clients(settings=cfg)
        logger.info("weekly_reports_completed", count=len(summary))

    scheduler.add_job(_job, trigger=trigger, id="weekly_client_reports", replace_existing=True)
    return scheduler
