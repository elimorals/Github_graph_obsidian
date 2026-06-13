import uuid
from sqlalchemy import select, or_, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.schemas import Repo, RepoProfile, RepoRelation


class GraphService:
    """Build graph payloads (nodes + edges) for the frontend Cytoscape view."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_graph(
        self,
        category: str | None = None,
        language: str | None = None,
        min_strength: float = 0.5,
        limit: int = 500,
    ) -> dict:
        stmt = (
            select(Repo, RepoProfile)
            .join(RepoProfile, RepoProfile.repo_id == Repo.id)
            .where(Repo.removed.is_(False))
        )
        if language:
            stmt = stmt.where(Repo.language == language)
        if category:
            stmt = stmt.where(RepoProfile.categories.any(category))
        stmt = stmt.order_by(desc(Repo.stars_count)).limit(limit)

        rows = (await self.db.execute(stmt)).all()

        nodes: list[dict] = []
        repo_ids: list[uuid.UUID] = []
        for repo, profile in rows:
            repo_ids.append(repo.id)
            nodes.append({
                "id": str(repo.id),
                "label": repo.full_name,
                "language": repo.language,
                "stars": repo.stars_count or 0,
                "categories": profile.categories or [],
                "technologies": profile.technologies or [],
                "summary": profile.summary,
                "complexity": profile.complexity_level,
            })

        if not repo_ids:
            return {"nodes": [], "edges": []}

        edge_stmt = (
            select(RepoRelation)
            .where(
                and_(
                    RepoRelation.strength >= min_strength,
                    RepoRelation.repo_a_id.in_(repo_ids),
                    RepoRelation.repo_b_id.in_(repo_ids),
                )
            )
            .limit(limit * 3)
        )
        edges = (await self.db.execute(edge_stmt)).scalars().all()
        edges_out = [
            {
                "source": str(e.repo_a_id),
                "target": str(e.repo_b_id),
                "type": e.relation_type,
                "strength": e.strength,
                "reasoning": e.reasoning,
            }
            for e in edges
        ]
        return {"nodes": nodes, "edges": edges_out}

    async def get_clusters(self) -> dict:
        """Group repos by their primary (first) category."""
        stmt = (
            select(RepoProfile.categories, Repo.id, Repo.full_name)
            .join(Repo, Repo.id == RepoProfile.repo_id)
            .where(Repo.removed.is_(False))
        )
        rows = (await self.db.execute(stmt)).all()

        clusters: dict[str, list[dict]] = {}
        for categories, repo_id, full_name in rows:
            primary = (categories or ["Other"])[0]
            clusters.setdefault(primary, []).append({
                "id": str(repo_id),
                "name": full_name,
            })

        return {
            "clusters": [
                {"category": cat, "size": len(items), "repos": items[:50]}
                for cat, items in sorted(clusters.items(), key=lambda x: -len(x[1]))
            ]
        }

    async def get_neighbors(
        self,
        repo_id: uuid.UUID,
        depth: int = 1,
        min_strength: float = 0.3,
    ) -> dict:
        """BFS from a root repo up to `depth` hops, returning the induced subgraph."""
        visited: set[uuid.UUID] = {repo_id}
        frontier: set[uuid.UUID] = {repo_id}
        all_edges: list[RepoRelation] = []

        for _ in range(depth):
            if not frontier:
                break
            stmt = select(RepoRelation).where(
                and_(
                    RepoRelation.strength >= min_strength,
                    or_(
                        RepoRelation.repo_a_id.in_(frontier),
                        RepoRelation.repo_b_id.in_(frontier),
                    ),
                )
            )
            edges = (await self.db.execute(stmt)).scalars().all()
            all_edges.extend(edges)

            new_frontier: set[uuid.UUID] = set()
            for e in edges:
                for nid in (e.repo_a_id, e.repo_b_id):
                    if nid not in visited:
                        visited.add(nid)
                        new_frontier.add(nid)
            frontier = new_frontier

        # Hydrate nodes
        nodes_stmt = (
            select(Repo, RepoProfile)
            .outerjoin(RepoProfile, RepoProfile.repo_id == Repo.id)
            .where(Repo.id.in_(visited))
        )
        rows = (await self.db.execute(nodes_stmt)).all()
        nodes = []
        for repo, profile in rows:
            nodes.append({
                "id": str(repo.id),
                "label": repo.full_name,
                "language": repo.language,
                "stars": repo.stars_count or 0,
                "categories": (profile.categories if profile else []) or [],
                "summary": profile.summary if profile else None,
                "is_root": repo.id == repo_id,
            })

        # Dedupe edges by sorted pair
        seen: set[tuple[str, str]] = set()
        edges_out: list[dict] = []
        for e in all_edges:
            pair = tuple(sorted([str(e.repo_a_id), str(e.repo_b_id)]))
            if pair in seen:
                continue
            seen.add(pair)
            edges_out.append({
                "source": str(e.repo_a_id),
                "target": str(e.repo_b_id),
                "type": e.relation_type,
                "strength": e.strength,
                "reasoning": e.reasoning,
            })

        return {"nodes": nodes, "edges": edges_out}
