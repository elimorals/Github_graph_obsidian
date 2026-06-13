import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_session, get_app_state, AppState
from app.services.obsidian_service import ObsidianService

router = APIRouter(prefix="/obsidian", tags=["obsidian"])


def _service(db: AsyncSession, state: AppState) -> ObsidianService:
    return ObsidianService(
        db=db,
        client=state.obsidian,
        embeddings=state.embeddings,
        vector_store=state.vector_store,
    )


@router.get("/health")
async def obsidian_health(state: AppState = Depends(get_app_state)):
    return {
        "enabled": state.obsidian.enabled,
        "transport": state.obsidian.transport,
        "root_folder": state.obsidian.root_folder,
        "ping": await state.obsidian.ping(),
    }


@router.post("/export-repo/{repo_id}")
async def export_repo(
    repo_id: uuid.UUID,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state),
):
    result = await _service(db, state).export_repo(str(repo_id))
    if result.get("status") == "not_found":
        raise HTTPException(404, "Repo not found")
    if result.get("status") == "disabled":
        raise HTTPException(503, "Obsidian integration not configured")
    return result


@router.post("/export-all-repos")
async def export_all_repos(
    limit: int | None = Query(None, ge=1, le=5000),
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state),
):
    result = await _service(db, state).export_all_repos(limit=limit)
    if result.get("status") == "disabled":
        raise HTTPException(503, "Obsidian integration not configured")
    return result


@router.post("/export-report/{report_id}")
async def export_report(
    report_id: uuid.UUID,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state),
):
    result = await _service(db, state).export_report(str(report_id))
    if result.get("status") == "not_found":
        raise HTTPException(404, "Report not found")
    if result.get("status") == "disabled":
        raise HTTPException(503, "Obsidian integration not configured")
    return result


@router.post("/sync-notes")
async def sync_notes(
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state),
):
    result = await _service(db, state).sync_user_notes()
    if result.get("status") == "disabled":
        raise HTTPException(503, "Obsidian integration not configured")
    return result
