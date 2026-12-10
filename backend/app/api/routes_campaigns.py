"""
API routes for listing clients, campaigns, and campaign performance metrics.

Role in the system : Powers the Campaigns explorer page in the frontend.
Read this after    : backend/app/mcp_servers/ads_data_queries.py
Key functions      : get_clients, get_campaigns, get_campaign_metrics
Design notes       : Reuses deterministic query functions from ads_data_queries rather than
                     duplicating SQL aggregations inside route handlers.
"""

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Campaign, DailyMetric
from app.db.session import get_session
from app.mcp_servers.ads_data_queries import (
    get_campaign_metrics_data,
    list_campaigns_data,
    list_clients_data,
)
from app.schemas.tool_models import CampaignSummary, ClientSummary, MetricRow

router = APIRouter(tags=["campaigns"])
SessionDep = Annotated[Session, Depends(get_session)]


@router.get("/clients", response_model=list[ClientSummary])
def get_clients(session: SessionDep) -> list[ClientSummary]:
    """List all marketing agency clients."""
    return list_clients_data(session)


@router.get("/campaigns", response_model=list[CampaignSummary])
def get_campaigns(
    session: SessionDep,
    client_id: int | None = None,
    channel: str | None = None,
    status: str | None = None,
) -> list[CampaignSummary]:
    """List campaigns with optional filtering by client, channel, and status."""
    return list_campaigns_data(session, client_id=client_id, channel=channel, status=status)


@router.get("/campaigns/{campaign_id}/metrics", response_model=list[MetricRow])
def get_campaign_metrics(
    campaign_id: int,
    session: SessionDep,
    start_date: date | None = None,
    end_date: date | None = None,
    granularity: Annotated[str, Query(pattern="^(day|week|total)$")] = "day",
) -> list[MetricRow]:
    """Return daily, weekly, or total metrics for a single campaign."""
    campaign = session.get(Campaign, campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail=f"Campaign {campaign_id} not found.")

    if end_date is None:
        latest = session.scalar(
            select(func.max(DailyMetric.date)).where(DailyMetric.campaign_id == campaign_id)
        )
        end_date = latest or date.today()
    if start_date is None:
        start_date = end_date - timedelta(days=29)

    return get_campaign_metrics_data(
        session=session,
        campaign_id=campaign_id,
        start_date=start_date,
        end_date=end_date,
        granularity=granularity,
    )
