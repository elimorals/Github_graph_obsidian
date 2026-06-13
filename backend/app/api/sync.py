from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_session, get_app_state, AppState
from app.services.sync_service import SyncService
from app.worker.ingestion import IngestionOrchestrator

router = APIRouter(prefix="/sync", tags=["sync"])


@router.get("/status")
async def get_sync_status(
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state)
):
    service = SyncService(db, state.cache, app_state=state)
    return await service.get_status()


@router.get("/stats")
async def get_stats(
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state)
):
    service = SyncService(db, state.cache, app_state=state)
    return await service.get_stats()


@router.get("/health")
async def health_check(
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state)
):
    service = SyncService(db, state.cache, app_state=state)
    return await service.health_check()


@router.post("/trigger")
async def trigger_sync(
    background_tasks: BackgroundTasks,
    incremental: bool = True,
    state: AppState = Depends(get_app_state)
):
    # Check if already running
    service = SyncService(None, state.cache)
    status = await state.cache.get_sync_status()
    if status and status.get("status") == "running":
        return {"status": "already_running"}

    # Run ingestion in background
    orchestrator = IngestionOrchestrator()
    background_tasks.add_task(orchestrator.run_sync, incremental=incremental)

    return {"status": "triggered", "incremental": incremental}
