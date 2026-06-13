import os
import pytest


def test_config_loads_from_env(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_test123")
    monkeypatch.setenv("GITHUB_USERNAME", "testuser")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    monkeypatch.setenv("PINECONE_API_KEY", "pc-test")
    monkeypatch.setenv("PINECONE_INDEX_NAME", "stargraph")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")

    from app.config import Settings
    settings = Settings()

    assert settings.github_token == "ghp_test123"
    assert settings.github_username == "testuser"
    assert settings.database_url == "postgresql+asyncpg://test:test@localhost:5432/test"
    assert settings.pinecone_index_name == "stargraph"


def test_config_has_defaults():
    from app.config import Settings
    settings = Settings(
        github_token="t",
        github_username="u",
        database_url="postgresql+asyncpg://x:x@localhost/x",
        redis_url="redis://localhost:6379/0",
        pinecone_api_key="p",
        pinecone_index_name="stargraph",
        openai_api_key="o",
        anthropic_api_key="a",
    )
    assert settings.github_stars_per_page == 100
    assert settings.embedding_model == "text-embedding-3-large"
    assert settings.embedding_dimensions == 3072
