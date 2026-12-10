"""
API routes for listing, approving, and rejecting agent-proposed actions.

Role in the system : Exposes the human-in-the-loop approval gate to the `/approvals` UI.
Read this after    : backend/app/services/approval_service.py
Key functions      : get_actions, post_approve_action, post_reject_action
Design notes       : Translates ApprovalError into clean 400/404 HTTP errors handled by the
                     standard error envelope middleware.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db.models import Campaign, ProposedAction
from app.db.session import get_session
from app.memory.faiss_store import FaissStore
from app.schemas.api_models import ActionDecisionRequest, ActionResponse
from app.services.approval_service import (
    ApprovalError,
    approve_action,
    list_actions,
    reject_action,
)

router = APIRouter(tags=["actions"])
SessionDep = Annotated[Session, Depends(get_session)]


def _resolve_store(request: Request) -> FaissStore:
    override = getattr(request.app.state, "faiss_store_override", None)
    if isinstance(override, FaissStore):
        return override
    store = FaissStore()
    store.load()
    return store


def _to_action_response(session: Session, action: ProposedAction) -> ActionResponse:
    campaign = session.get(Campaign, action.campaign_id)
    return ActionResponse(
        id=action.id,
        run_id=action.run_id,
        campaign_id=action.campaign_id,
        campaign_name=campaign.name if campaign else None,
        action_type=action.action_type,
        params=action.params,
        rationale=action.rationale,
        evidence=action.evidence,
        confidence=action.confidence,
        status=action.status,
        decided_at=action.decided_at,
        decision_note=action.decision_note,
        applied_at=action.applied_at,
        created_at=action.created_at,
    )


@router.get("/actions", response_model=list[ActionResponse])
def get_actions(
    session: SessionDep,
    status: str | None = None,
) -> list[ActionResponse]:
    """List proposed actions, optionally filtered by status (`pending`, `applied`, `rejected`)."""
    actions = list_actions(session, status=status)
    return [_to_action_response(session, act) for act in actions]


@router.post("/actions/{action_id}/approve", response_model=ActionResponse)
def post_approve_action(
    action_id: int,
    request: Request,
    session: SessionDep,
    body: ActionDecisionRequest | None = None,
) -> ActionResponse:
    """Approve a pending action, apply it to the DB, log audit trail, and update FAISS."""
    note = body.note if body else None
    store = _resolve_store(request)
    try:
        updated = approve_action(session, action_id=action_id, note=note, store=store)
        session.commit()
    except ApprovalError as exc:
        session.rollback()
        code = 404 if "not found" in str(exc).lower() else 400
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    return _to_action_response(session, updated)


@router.post("/actions/{action_id}/reject", response_model=ActionResponse)
def post_reject_action(
    action_id: int,
    request: Request,
    session: SessionDep,
    body: ActionDecisionRequest | None = None,
) -> ActionResponse:
    """Reject a pending action, record the reviewer note, and store rejection insight."""
    note = body.note if body else None
    store = _resolve_store(request)
    try:
        updated = reject_action(session, action_id=action_id, note=note, store=store)
        session.commit()
    except ApprovalError as exc:
        session.rollback()
        code = 404 if "not found" in str(exc).lower() else 400
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    return _to_action_response(session, updated)
