import uuid
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_session
from app.services.graph_service import GraphService

router = APIRouter(prefix="/graph", tags=["graph"])


@router.get("")
async def get_graph(
    category: str | None = None,
    language: str | None = None,
    min_strength: float = 0.5,
    limit: int = 500,
    db: AsyncSession = Depends(get_db_session)
):
    service = GraphService(db)
    return await service.get_graph(
        category=category,
        language=language,
        min_strength=min_strength,
        limit=limit
    )


@router.get("/clusters")
async def get_clusters(db: AsyncSession = Depends(get_db_session)):
    service = GraphService(db)
    return await service.get_clusters()


@router.get("/repo/{repo_id}/neighbors")
async def get_neighbors(
    repo_id: uuid.UUID,
    depth: int = Query(1, ge=1, le=2),
    min_strength: float = 0.3,
    db: AsyncSession = Depends(get_db_session)
):
    service = GraphService(db)
    return await service.get_neighbors(
        repo_id=repo_id,
        depth=depth,
        min_strength=min_strength
    )
