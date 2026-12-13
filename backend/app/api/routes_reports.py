"""
API routes for listing, viewing, and manually triggering weekly client reports.

Role in the system : Powers the `/reports` page and manual "Generate now" button.
Read this after    : backend/app/services/report_service.py
Key functions      : get_reports, get_report_detail, post_generate_reports
Design notes       : Uses idempotent report generation so repeated clicks for the same week
                     never create duplicate report rows.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db.models import Client, Report
from app.db.session import get_session
from app.memory.faiss_store import FaissStore
from app.schemas.api_models import ReportGenerateRequest, ReportResponse
from app.services.report_service import (
    generate_weekly_report_for_client,
    get_report,
    list_reports,
)
from app.services.weekly_report_scheduler import run_weekly_reports_for_all_clients

router = APIRouter(tags=["reports"])
SessionDep = Annotated[Session, Depends(get_session)]


def _resolve_store(request: Request) -> FaissStore:
    override = getattr(request.app.state, "faiss_store_override", None)
    if isinstance(override, FaissStore):
        return override
    store = FaissStore()
    store.load()
    return store


def _to_report_response(session: Session, report: Report) -> ReportResponse:
    client = session.get(Client, report.client_id)
    return ReportResponse(
        id=report.id,
        client_id=report.client_id,
        client_name=client.name if client else None,
        period_start=report.period_start,
        period_end=report.period_end,
        markdown_body=report.markdown_body,
        delivered_via=report.delivered_via,
        created_at=report.created_at,
    )


@router.get("/reports", response_model=list[ReportResponse])
def get_reports(
    session: SessionDep,
    client_id: int | None = None,
) -> list[ReportResponse]:
    """List saved weekly reports ordered newest first."""
    return [_to_report_response(session, r) for r in list_reports(session, client_id=client_id)]


@router.get("/reports/{report_id}", response_model=ReportResponse)
def get_report_detail(
    report_id: int,
    session: SessionDep,
) -> ReportResponse:
    """Retrieve full Markdown body and metadata for one report."""
    report = get_report(session, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"Report {report_id} not found.")
    return _to_report_response(session, report)


@router.post("/reports/generate")
def post_generate_reports(
    request: Request,
    session: SessionDep,
    body: ReportGenerateRequest | None = None,
) -> dict[str, Any]:
    """Trigger idempotent weekly report generation for one client or all clients."""
    req = body or ReportGenerateRequest()
    store = _resolve_store(request)

    if req.client_id is not None:
        try:
            report, created, delivery = generate_weekly_report_for_client(
                session,
                client_id=req.client_id,
                week_start=req.week_start,
                store=store,
                force=req.force,
            )
            session.commit()
        except ValueError as exc:
            session.rollback()
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {
            "results": [
                {
                    "client_id": req.client_id,
                    "report_id": report.id,
                    "created": created,
                    "delivery": delivery,
                }
            ]
        }

    results = run_weekly_reports_for_all_clients(
        session=session,
        week_start=req.week_start,
        store=store,
        force=req.force,
    )
    session.commit()
    return {"results": results}
