import pytest
from datetime import datetime, timezone
from sqlalchemy import select
from app.models.schemas import Repo, RepoProfile, RepoRelation, SyncLog


async def test_create_repo(db_session):
    repo = Repo(
        github_id=12345,
        full_name="owner/repo",
        description="A test repo",
        language="Python",
        topics=["ai", "ml"],
        stars_count=100,
        forks_count=10,
        license="MIT",
        pushed_at=datetime.now(timezone.utc),
        created_at=datetime.now(timezone.utc),
        starred_at=datetime.now(timezone.utc),
    )
    db_session.add(repo)
    await db_session.commit()

    result = await db_session.execute(select(Repo).where(Repo.github_id == 12345))
    saved = result.scalar_one()
    assert saved.full_name == "owner/repo"
    assert saved.sync_status == "pending"
    assert saved.removed is False


async def test_create_repo_profile(db_session):
    repo = Repo(github_id=1, full_name="a/b", language="Python")
    db_session.add(repo)
    await db_session.commit()

    profile = RepoProfile(
        repo_id=repo.id,
        summary="A cool ML library",
        categories=["AI/ML"],
        technologies=["Python", "PyTorch"],
        capabilities=["training", "inference"],
        integration_points=["Python SDK"],
        use_cases=["Train models"],
        complexity_level="intermediate",
        model_used="claude-haiku-4-5-20251001",
    )
    db_session.add(profile)
    await db_session.commit()

    result = await db_session.execute(
        select(RepoProfile).where(RepoProfile.repo_id == repo.id)
    )
    saved = result.scalar_one()
    assert saved.summary == "A cool ML library"
    assert "AI/ML" in saved.categories


async def test_create_repo_relation(db_session):
    repo_a = Repo(github_id=1, full_name="a/one", language="Python")
    repo_b = Repo(github_id=2, full_name="b/two", language="Python")
    db_session.add_all([repo_a, repo_b])
    await db_session.commit()

    relation = RepoRelation(
        repo_a_id=repo_a.id,
        repo_b_id=repo_b.id,
        relation_type="complementary",
        strength=0.85,
        reasoning="Both focus on ML inference",
    )
    db_session.add(relation)
    await db_session.commit()

    result = await db_session.execute(
        select(RepoRelation).where(RepoRelation.repo_a_id == repo_a.id)
    )
    saved = result.scalar_one()
    assert saved.strength == 0.85
    assert saved.relation_type == "complementary"


async def test_create_sync_log(db_session):
    log = SyncLog(status="running")
    db_session.add(log)
    await db_session.commit()

    result = await db_session.execute(select(SyncLog).where(SyncLog.status == "running"))
    saved = result.scalar_one()
    assert saved.repos_added == 0
    assert saved.finished_at is None
