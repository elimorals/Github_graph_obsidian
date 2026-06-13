import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_session
from app.services.repos_service import ReposService

router = APIRouter(prefix="/repos", tags=["repos"])


@router.get("")
async def list_repos(
    search: str | None = None,
    category: str | None = None,
    language: str | None = None,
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
        sort=sort,  # type: ignore[arg-type]
        order=order,  # type: ignore[arg-type]
        limit=limit,
        offset=offset,
    )


@router.get("/{repo_id}")
async def get_repo(
    repo_id: uuid.UUID,
    db: AsyncSession = Depends(get_db_session),
):
    service = ReposService(db)
    repo = await service.get_repo(repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repo not found")
    return repo
