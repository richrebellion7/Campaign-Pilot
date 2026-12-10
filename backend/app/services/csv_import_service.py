"""
CSV campaign metrics import service with row-level validation and upsert semantics.

Role in the system : Powers `POST /api/data/upload` from the Settings UI.
Read this after    : backend/app/db/models.py, docs/sample_upload.csv
Key functions      : import_campaign_csv
Design notes       : Validates every row individually so bad rows return clear per-row errors
                     while valid rows upsert deterministically on `(campaign_id, date)`.
                     Creates unknown campaigns automatically under the target client.
"""

from __future__ import annotations

import csv
import io
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Campaign, Client, DailyMetric
from app.schemas.api_models import CsvRowError, CsvUploadResponse

REQUIRED_COLUMNS: tuple[str, ...] = (
    "date",
    "campaign_name",
    "channel",
    "impressions",
    "clicks",
    "spend",
    "conversions",
    "revenue",
)
VALID_CHANNELS: frozenset[str] = frozenset({"google_search", "meta_ads", "youtube", "linkedin"})


def _validate_and_parse_row(
    row: dict[str, str | None],
) -> tuple[date, str, str, int, int, float, int, float]:
    """Validate and coerce one CSV dict row into typed campaign metric fields."""
    raw_date = (row.get("date") or "").strip()
    parsed_date = date.fromisoformat(raw_date)

    camp_name = (row.get("campaign_name") or "").strip()
    if not camp_name:
        raise ValueError("campaign_name cannot be empty")

    channel = (row.get("channel") or "").strip().lower()
    if channel not in VALID_CHANNELS:
        raise ValueError(f"channel must be one of {sorted(VALID_CHANNELS)}, got '{channel}'")

    impressions = int((row.get("impressions") or "").strip())
    clicks = int((row.get("clicks") or "").strip())
    spend = float((row.get("spend") or "").strip())
    conversions = int((row.get("conversions") or "").strip())
    revenue = float((row.get("revenue") or "").strip())

    if impressions < 0 or clicks < 0 or conversions < 0 or spend < 0 or revenue < 0:
        raise ValueError("numeric metrics cannot be negative")
    if clicks > impressions:
        raise ValueError("clicks cannot exceed impressions")

    return parsed_date, camp_name, channel, impressions, clicks, spend, conversions, revenue


def import_campaign_csv(
    session: Session,
    client_id: int,
    csv_text: str,
) -> CsvUploadResponse:
    """Parse, validate, and upsert daily campaign metrics from a CSV string."""
    client = session.get(Client, client_id)
    if client is None:
        raise ValueError(f"Client {client_id} does not exist.")

    reader = csv.DictReader(io.StringIO(csv_text))
    if reader.fieldnames is None:
        raise ValueError("CSV file is empty or missing a header row.")

    missing = [col for col in REQUIRED_COLUMNS if col not in reader.fieldnames]
    if missing:
        raise ValueError(f"CSV missing required columns: {', '.join(missing)}")

    existing_campaigns = {
        c.name: c
        for c in session.scalars(select(Campaign).where(Campaign.client_id == client_id)).all()
    }
    campaigns_created: list[str] = []
    errors: list[CsvRowError] = []
    rows_processed = 0
    rows_upserted = 0

    for idx, raw_row in enumerate(reader, start=2):
        rows_processed += 1
        try:
            day, camp_name, channel, imp, clicks, spend, conv, rev = _validate_and_parse_row(
                raw_row
            )
        except Exception as exc:
            errors.append(CsvRowError(row_number=idx, error=str(exc)))
            continue

        campaign = existing_campaigns.get(camp_name)
        if campaign is None:
            campaign = Campaign(
                client_id=client_id,
                channel=channel,
                name=camp_name,
                objective="leads" if channel == "linkedin" else "sales",
                daily_budget=max(50.0, round(spend * 1.1, 2)),
                status="active",
                notes="",
            )
            session.add(campaign)
            session.flush()
            existing_campaigns[camp_name] = campaign
            campaigns_created.append(camp_name)

        existing_metric = session.scalar(
            select(DailyMetric).where(
                DailyMetric.campaign_id == campaign.id,
                DailyMetric.date == day,
            )
        )
        if existing_metric is None:
            session.add(
                DailyMetric(
                    campaign_id=campaign.id,
                    date=day,
                    impressions=imp,
                    clicks=clicks,
                    spend=round(spend, 2),
                    conversions=conv,
                    revenue=round(rev, 2),
                )
            )
            session.flush()
        else:
            existing_metric.impressions = imp
            existing_metric.clicks = clicks
            existing_metric.spend = round(spend, 2)
            existing_metric.conversions = conv
            existing_metric.revenue = round(rev, 2)

        rows_upserted += 1

    session.flush()
    return CsvUploadResponse(
        client_id=client_id,
        rows_processed=rows_processed,
        rows_upserted=rows_upserted,
        campaigns_created=campaigns_created,
        errors=errors,
    )
