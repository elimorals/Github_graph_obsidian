import csv
import io
import json
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit_api import api_limiter
from app.dependencies import get_db_session, get_app_state, AppState
from app.services.repos_service import ReposService

router = APIRouter(prefix="/repos", tags=["repos"])


@router.get("")
@api_limiter.limit("120/minute")
async def list_repos(
    request: Request,
    search: str | None = Query(None, max_length=200),
    category: str | None = Query(None, max_length=80),
    language: str | None = Query(None, max_length=80),
    sync_status: str | None = Query(
        None, pattern="^(pending|done|error)$"
    ),
    sort: str = Query("stars", pattern="^(stars|name|recent|starred)$"),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session),
):
    service = ReposService(db)
    return await service.list_repos(
        search=search,
        category=category,
        language=language,
        sync_status=sync_status,
        sort=sort,  # type: ignore[arg-type]
        order=order,  # type: ignore[arg-type]
        limit=limit,
        offset=offset,
    )


@router.get("/export")
@api_limiter.limit("5/minute")
async def export_repos(
    request: Request,
    format: str = Query("csv", pattern="^(csv|json)$"),
    search: str | None = Query(None, max_length=200),
    category: str | None = Query(None, max_length=80),
    language: str | None = Query(None, max_length=80),
    db: AsyncSession = Depends(get_db_session),
):
    service = ReposService(db)

    if format == "csv":
        async def csv_stream():
            fieldnames = [
                "id",
                "full_name",
                "description",
                "language",
                "stars",
                "forks",
                "topics",
                "category",
                "categories",
                "technologies",
                "complexity",
                "sync_status",
                "starred_at",
                "pushed_at",
                "summary",
            ]
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate(0)

            async for item in service.iter_all_for_export(
                search=search, category=category, language=language
            ):
                flat = dict(item)
                # Lists → semicolon-separated for CSV friendliness
                for key in ("topics", "categories", "technologies"):
                    if isinstance(flat.get(key), list):
                        flat[key] = ";".join(flat[key])
                writer.writerow(flat)
                yield buf.getvalue()
                buf.seek(0)
                buf.truncate(0)

        return StreamingResponse(
            csv_stream(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=stargraph-catalogue.csv"},
        )

    # JSON streaming as an array
    async def json_stream():
        yield "[\n"
        first = True
        async for item in service.iter_all_for_export(
            search=search, category=category, language=language
        ):
            prefix = "" if first else ",\n"
            yield prefix + json.dumps(item, ensure_ascii=False, default=str)
            first = False
        yield "\n]\n"

    return StreamingResponse(
        json_stream(),
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=stargraph-catalogue.json"},
    )


@router.get("/{repo_id}")
@api_limiter.limit("120/minute")
async def get_repo(
    request: Request,
    repo_id: uuid.UUID,
    db: AsyncSession = Depends(get_db_session),
):
    service = ReposService(db)
    repo = await service.get_repo(repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repo not found")
    return repo


@router.post("/{repo_id}/reprocess")
@api_limiter.limit("20/minute")
async def reprocess_repo(
    request: Request,
    repo_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state),
):
    """Mark a single repo as pending and re-run its profile + embeddings + relations."""
    service = ReposService(db)
    ok = await service.mark_for_reprocess(repo_id)
    if not ok:
        raise HTTPException(404, "Repo not found")

    # Lazy import to avoid circular references when registering the router.
    from app.worker.ingestion import IngestionOrchestrator

    async def _task() -> None:
        orch = IngestionOrchestrator()
        async with orch.session_factory() as session:
            repo = await session.get(
                __import__("app.models.schemas", fromlist=["Repo"]).Repo, repo_id
            )
            if repo is None:
                return
            try:
                await orch._process_repo(session, repo)
                await orch._build_relations_for(session, repo)
            finally:
                await orch._close()

    background_tasks.add_task(_task)
    return {"status": "queued", "id": str(repo_id)}
