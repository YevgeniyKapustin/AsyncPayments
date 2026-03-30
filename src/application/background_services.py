import logging

from src.application.background_service import BackgroundService
from src.infrastructure.messaging.outbox import OutboxPublisher

logger = logging.getLogger(__name__)


class BackgroundServiceManager:
    """Manage startup and shutdown of background services."""

    def __init__(self, services: list[BackgroundService]) -> None:
        self.services = services

    async def start(self) -> None:
        logger.info(f"Starting {len(self.services)} background services")
        for service in self.services:
            await service.start()

    async def stop(self) -> None:
        logger.info(f"Stopping {len(self.services)} background services")
        for service in reversed(self.services):
            await service.stop()


def get_background_services() -> list[BackgroundService]:
    return [OutboxPublisher()]
