"""
Unit tests for CSV campaign metrics import validation and upsert semantics.

Role in the system : Verifies M8 CSV import per-row errors, campaign creation, and upserts.
Read this after    : backend/app/services/csv_import_service.py
Key functions      : test_csv_import_creates_unknown_campaign_and_upserts,
                     test_csv_import_returns_per_row_validation_errors
Design notes       : Uses seeded in-memory SQLite session from conftest.py.
"""

from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Campaign, DailyMetric
from app.services.csv_import_service import import_campaign_csv


def test_csv_import_creates_unknown_campaign_and_upserts(
    seeded_session: tuple[Session, dict[str, Any]],
) -> None:
    """Verify CSV import creates unknown campaigns and upserts existing dates cleanly."""
    session, _ = seeded_session
    csv_data = (
        "date,campaign_name,channel,impressions,clicks,spend,conversions,revenue\n"
        "2026-12-15,Glow Holiday Promo,meta_ads,10000,250,200.00,10,900.00\n"
        "2026-12-15,Glow Holiday Promo,meta_ads,12000,300,250.00,12,1100.00\n"
    )
    res = import_campaign_csv(session, client_id=1, csv_text=csv_data)
    assert res.rows_processed == 2
    assert res.rows_upserted == 2
    assert res.campaigns_created == ["Glow Holiday Promo"]
    assert res.errors == []

    camp = session.scalar(select(Campaign).where(Campaign.name == "Glow Holiday Promo"))
    assert camp is not None
    rows = list(
        session.scalars(select(DailyMetric).where(DailyMetric.campaign_id == camp.id)).all()
    )
    assert len(rows) == 1
    assert rows[0].spend == 250.0
    assert rows[0].conversions == 12


def test_csv_import_returns_per_row_validation_errors(
    seeded_session: tuple[Session, dict[str, Any]],
) -> None:
    """Verify invalid rows emit per-row errors while valid rows still succeed."""
    session, _ = seeded_session
    csv_data = (
        "date,campaign_name,channel,impressions,clicks,spend,conversions,revenue\n"
        "bad-date,Glow Holiday Promo,meta_ads,1000,50,25.00,1,90.00\n"
        "2026-12-16,Glow Holiday Promo,tiktok,1000,50,25.00,1,90.00\n"
        "2026-12-16,Glow Holiday Promo,meta_ads,100,200,25.00,1,90.00\n"
        "2026-12-16,Glow Holiday Promo,meta_ads,1000,50,25.00,2,180.00\n"
    )
    res = import_campaign_csv(session, client_id=1, csv_text=csv_data)
    assert res.rows_processed == 4
    assert res.rows_upserted == 1
    assert len(res.errors) == 3
    assert [e.row_number for e in res.errors] == [2, 3, 4]

    with pytest.raises(ValueError, match="missing required columns"):
        import_campaign_csv(session, client_id=1, csv_text="date,spend\n2026-12-16,10\n")
