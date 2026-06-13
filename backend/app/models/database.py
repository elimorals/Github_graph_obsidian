from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.config import get_settings


def create_engine():
    settings = get_settings()
    return create_async_engine(settings.database_url, echo=False)


def create_session_factory(engine=None):
    if engine is None:
        engine = create_engine()
    return async_sessionmaker(engine, expire_on_commit=False)
