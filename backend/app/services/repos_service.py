import uuid
from typing import Literal

from sqlalchemy import select, func, or_, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.schemas import Repo, RepoProfile, RepoRelation


SortKey = Literal["stars", "name", "recent", "starred"]
SortOrder = Literal["asc", "desc"]


class ReposService:
    """Catalogue queries — list + filter + detail.

    The /graph view only shows repos that have at least one relation;
    this service exposes the flat list so the user can browse anything starred,
    even if it never got a relation built.
    """

    SORT_COLUMNS = {
        "stars": Repo.stars_count,
        "name": Repo.full_name,
        "recent": Repo.pushed_at,
        "starred": Repo.starred_at,
    }

    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_repos(
        self,
        search: str | None = None,
        category: str | None = None,
        language: str | None = None,
        sync_status: str | None = None,
        sort: SortKey = "stars",
        order: SortOrder = "desc",
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        base = (
            select(Repo, RepoProfile)
            .outerjoin(RepoProfile, RepoProfile.repo_id == Repo.id)
            .where(Repo.removed.is_(False))
        )

        if search:
            pat = f"%{search.lower()}%"
            base = base.where(
                or_(
                    func.lower(Repo.full_name).like(pat),
                    and_(
                        Repo.description.is_not(None),
                        func.lower(Repo.description).like(pat),
                    ),
                    and_(
                        RepoProfile.summary.is_not(None),
                        func.lower(RepoProfile.summary).like(pat),
                    ),
                )
            )

        if language:
            base = base.where(Repo.language == language)

        if category:
            base = base.where(RepoProfile.categories.any(category))

        if sync_status:
            base = base.where(Repo.sync_status == sync_status)

        sort_col = self.SORT_COLUMNS.get(sort, Repo.stars_count)
        sort_expr = sort_col.desc() if order == "desc" else sort_col.asc()

        # Count total before pagination
        count_stmt = select(func.count()).select_from(base.subquery())
        total = (await self.db.execute(count_stmt)).scalar() or 0

        # Paginated rows
        paged = base.order_by(sort_expr.nullslast()).limit(limit).offset(offset)
        rows = (await self.db.execute(paged)).all()

        items: list[dict] = []
        for repo, profile in rows:
            items.append({
                "id": str(repo.id),
                "full_name": repo.full_name,
                "description": repo.description,
                "language": repo.language,
                "stars": repo.stars_count or 0,
                "forks": repo.forks_count or 0,
                "topics": repo.topics or [],
                "starred_at": repo.starred_at.isoformat() if repo.starred_at else None,
                "pushed_at": repo.pushed_at.isoformat() if repo.pushed_at else None,
                "summary": profile.summary if profile else None,
                "categories": profile.categories if profile else [],
                "category": (profile.categories[0] if profile and profile.categories else None),
                "technologies": profile.technologies if profile else [],
                "complexity": profile.complexity_level if profile else None,
                "sync_status": repo.sync_status,
            })

        return {
            "items": items,
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": offset + len(items) < total,
        }

    async def iter_all_for_export(
        self,
        search: str | None = None,
        category: str | None = None,
        language: str | None = None,
    ):
        """Yield repo dicts for CSV/JSON export, page by page (gap 14)."""
        offset = 0
        PAGE = 500
        while True:
            page = await self.list_repos(
                search=search,
                category=category,
                language=language,
                sort="starred",
                order="desc",
                limit=PAGE,
                offset=offset,
            )
            items = page["items"]
            if not items:
                break
            for item in items:
                yield item
            if not page["has_more"]:
                break
            offset += PAGE

    async def mark_for_reprocess(self, repo_id: uuid.UUID) -> bool:
        """Set sync_status='pending' so the next sync or background task picks it up."""
        repo = await self.db.get(Repo, repo_id)
        if repo is None:
            return False
        repo.sync_status = "pending"
        await self.db.commit()
        return True

    async def get_repo(self, repo_id: uuid.UUID) -> dict | None:
        stmt = (
            select(Repo, RepoProfile)
            .outerjoin(RepoProfile, RepoProfile.repo_id == Repo.id)
            .where(Repo.id == repo_id)
        )
        row = (await self.db.execute(stmt)).first()
        if not row:
            return None
        repo, profile = row

        # Count relations as a hint of how connected the repo is
        rel_count_stmt = select(func.count(RepoRelation.id)).where(
            or_(
                RepoRelation.repo_a_id == repo_id,
                RepoRelation.repo_b_id == repo_id,
            )
        )
        rel_count = (await self.db.execute(rel_count_stmt)).scalar() or 0

        return {
            "id": str(repo.id),
            "full_name": repo.full_name,
            "description": repo.description,
            "language": repo.language,
            "stars": repo.stars_count or 0,
            "forks": repo.forks_count or 0,
            "license": repo.license,
            "topics": repo.topics or [],
            "starred_at": repo.starred_at.isoformat() if repo.starred_at else None,
            "pushed_at": repo.pushed_at.isoformat() if repo.pushed_at else None,
            "created_at": repo.created_at.isoformat() if repo.created_at else None,
            "last_synced_at": (
                repo.last_synced_at.isoformat() if repo.last_synced_at else None
            ),
            "sync_status": repo.sync_status,
            "summary": profile.summary if profile else None,
            "categories": profile.categories if profile else [],
            "category": (profile.categories[0] if profile and profile.categories else None),
            "technologies": profile.technologies if profile else [],
            "capabilities": profile.capabilities if profile else [],
            "integration_points": profile.integration_points if profile else [],
            "use_cases": profile.use_cases if profile else [],
            "complexity": profile.complexity_level if profile else None,
            "model_used": profile.model_used if profile else None,
            "relation_count": rel_count,
        }
