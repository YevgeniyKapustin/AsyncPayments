import logging
from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.bootstrap.config import get_settings

logger = logging.getLogger(__name__)


class DatabaseManager:
    def __init__(self) -> None:
        self._engine: AsyncEngine | None = None
        self._sessionmaker: async_sessionmaker[AsyncSession] | None = None

    async def init(self) -> None:
        if self._engine is not None and self._sessionmaker is not None:
            return

        settings = get_settings()
        logger.info("Initializing database engine")
        self._engine = create_async_engine(settings.database.database_url, future=True)
        self._sessionmaker = async_sessionmaker(
            self._engine,
            expire_on_commit=False,
            class_=AsyncSession,
        )

    async def dispose(self) -> None:
        if self._engine is not None:
            logger.info("Disposing database engine")
            await self._engine.dispose()

        self._engine = None
        self._sessionmaker = None

    def get_sessionmaker(self) -> async_sessionmaker[AsyncSession]:
        if self._sessionmaker is None:
            msg = "Database sessionmaker is not initialized."
            raise RuntimeError(msg)
        return self._sessionmaker

    async def get_session(self) -> AsyncIterator[AsyncSession]:
        sessionmaker = self.get_sessionmaker()
        async with sessionmaker() as session:
            yield session


@lru_cache
def get_database_manager() -> DatabaseManager:
    return DatabaseManager()
