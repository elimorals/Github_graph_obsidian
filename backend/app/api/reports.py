import json
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.core.rate_limit_api import api_limiter
from app.dependencies import get_db_session, get_app_state, AppState
from app.services.report_service import ReportService

router = APIRouter(prefix="/reports", tags=["reports"])


class ReportGenerateRequest(BaseModel):
    type: str = Field(..., max_length=64)
    filters: Optional[dict] = None
    focus_areas: Optional[list[str]] = Field(None, max_length=10)


@router.post("/generate")
@api_limiter.limit("5/minute")
async def generate_report(
    request: Request,
    body: ReportGenerateRequest,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state),
):
    # Per-item length is also bounded so a focus list of huge strings can't pass.
    if body.focus_areas:
        if any(len(f or "") > 200 for f in body.focus_areas):
            raise HTTPException(422, "focus_areas items must be <= 200 chars")

    service = ReportService(db, state.rag, state.llm)

    async def event_generator():
        async for chunk, report_id in service.generate(
            report_type=body.type,
            filters=body.filters,
            focus_areas=body.focus_areas,
        ):
            yield {
                "event": "message",
                "data": json.dumps(
                    {"text": chunk, "report_id": str(report_id)}
                ),
            }

    return EventSourceResponse(event_generator())


@router.get("")
@api_limiter.limit("60/minute")
async def list_reports(
    request: Request,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state),
):
    service = ReportService(db, state.rag, state.llm)
    return await service.list_reports()


@router.get("/{report_id}")
@api_limiter.limit("60/minute")
async def get_report(
    request: Request,
    report_id: uuid.UUID,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state),
):
    service = ReportService(db, state.rag, state.llm)
    report = await service.get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return report


@router.get("/{report_id}/export")
@api_limiter.limit("30/minute")
async def export_report(
    request: Request,
    report_id: uuid.UUID,
    format: str = Query("md", enum=["md", "html"]),
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state),
):
    service = ReportService(db, state.rag, state.llm)
    try:
        content, media_type, filename = await service.export_report(
            report_id, format=format
        )
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
