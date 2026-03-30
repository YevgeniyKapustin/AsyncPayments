from abc import ABC, abstractmethod


class BackgroundService(ABC):
    @abstractmethod
    async def start(self) -> None:
        """Start the background service."""

    @abstractmethod
    async def stop(self) -> None:
        """Stop the background service."""
