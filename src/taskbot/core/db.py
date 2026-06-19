from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from taskbot.core.config import Settings
from taskbot.domain.models import Base

engine: AsyncEngine | None = None
async_session: async_sessionmaker[AsyncSession] | None = None


def init_db(settings: Settings) -> None:
    global engine, async_session
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    async_session = async_sessionmaker(engine, expire_on_commit=False)


async def create_schema() -> None:
    if engine is None:
        raise RuntimeError("Database is not initialized")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    if engine is not None:
        await engine.dispose()


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    if async_session is None:
        raise RuntimeError("Database is not initialized")
    async with async_session() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
