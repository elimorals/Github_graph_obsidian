from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit_api import api_limiter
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
@api_limiter.limit("5/minute")
async def trigger_sync(
    request: Request,
    background_tasks: BackgroundTasks,
    incremental: bool = True,
    reconcile_removed: bool = False,
    state: AppState = Depends(get_app_state)
):
    status = await state.cache.get_sync_status()
    if status and status.get("status") in ("running", "processing", "fetching", "relating"):
        return {"status": "already_running"}

    orchestrator = IngestionOrchestrator()
    background_tasks.add_task(
        orchestrator.run_sync,
        incremental=incremental,
        reconcile_removed=reconcile_removed,
    )

    return {
        "status": "triggered",
        "incremental": incremental,
        "reconcile_removed": reconcile_removed,
    }


@router.post("/cancel")
@api_limiter.limit("10/minute")
async def cancel_sync(
    request: Request,
    state: AppState = Depends(get_app_state),
):
    """Request a graceful stop. The worker checks between repos and exits clean."""
    await state.cache.request_sync_cancel()
    return {"status": "cancel_requested"}
