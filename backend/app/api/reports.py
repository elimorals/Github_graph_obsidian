import json
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_session, get_app_state, AppState
from app.services.report_service import ReportService

router = APIRouter(prefix="/reports", tags=["reports"])


class ReportGenerateRequest(BaseModel):
    type: str
    filters: Optional[dict] = None
    focus_areas: Optional[list[str]] = None


@router.post("/generate")
async def generate_report(
    request: ReportGenerateRequest,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state)
):
    service = ReportService(db, state.rag, state.llm)

    async def event_generator():
        async for chunk, report_id in service.generate(
            report_type=request.type,
            filters=request.filters,
            focus_areas=request.focus_areas
        ):
            yield {
                "event": "message",
                "data": json.dumps({
                    "text": chunk,
                    "report_id": str(report_id)
                })
            }

    return EventSourceResponse(event_generator())


@router.get("")
async def list_reports(
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state)
):
    service = ReportService(db, state.rag, state.llm)
    return await service.list_reports()


@router.get("/{report_id}")
async def get_report(
    report_id: uuid.UUID,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state)
):
    service = ReportService(db, state.rag, state.llm)
    report = await service.get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return report


@router.get("/{report_id}/export")
async def export_report(
    report_id: uuid.UUID,
    format: str = Query("md", enum=["md", "html"]),
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state)
):
    service = ReportService(db, state.rag, state.llm)
    try:
        content, media_type, filename = await service.export_report(report_id, format=format)
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
