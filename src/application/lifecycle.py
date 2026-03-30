import logging

from src.application.background_services import (
    BackgroundServiceManager,
    get_background_services,
)
from src.infrastructure.db.engine import DatabaseManager, get_database_manager

logger = logging.getLogger(__name__)


class ApplicationLifecycle:
    """Coordinate application startup and shutdown resources."""

    def __init__(
        self,
        db_manager: DatabaseManager | None = None,
        service_manager: BackgroundServiceManager | None = None,
    ) -> None:
        self._db_manager = db_manager or get_database_manager()
        self._service_manager = service_manager or BackgroundServiceManager(
            get_background_services()
        )

    async def startup(self) -> None:
        """Initialize application resources."""

        logger.info("Initializing application resources")
        await self._db_manager.init()
        await self._service_manager.start()

    async def shutdown(self) -> None:
        """Release application resources."""

        logger.info("Releasing application resources")
        await self._service_manager.stop()
        await self._db_manager.dispose()
