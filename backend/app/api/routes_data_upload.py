"""
API route for uploading campaign daily metrics CSV files.

Role in the system : Exposes `POST /api/data/upload` for importing external campaign CSVs.
Read this after    : backend/app/services/csv_import_service.py
Key functions      : upload_campaign_csv
Design notes       : Enforces max upload size and returns per-row validation errors without
                     aborting valid rows.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.session import get_session
from app.schemas.api_models import CsvUploadResponse
from app.services.csv_import_service import import_campaign_csv

router = APIRouter(tags=["data"])
SessionDep = Annotated[Session, Depends(get_session)]


@router.post("/data/upload", response_model=CsvUploadResponse)
async def upload_campaign_csv(
    client_id: Annotated[int, Form()],
    file: Annotated[UploadFile, File()],
    session: SessionDep,
) -> CsvUploadResponse:
    """Import and upsert campaign daily metrics from an uploaded CSV file."""
    raw_bytes = await file.read()
    max_bytes = get_settings().max_request_bytes
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"CSV file exceeds maximum allowed size ({max_bytes} bytes).",
        )

    try:
        csv_text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV file must be UTF-8 encoded.") from exc

    try:
        result = import_campaign_csv(session=session, client_id=client_id, csv_text=csv_text)
        session.commit()
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result
