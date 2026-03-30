import asyncio
import logging
from contextlib import suppress

from sqlalchemy.ext.asyncio import AsyncSession

from src.application.background_service import BackgroundService
from src.application.payment import use_cases as payment_use_cases
from src.bootstrap.config import get_settings
from src.infrastructure.db.engine import get_database_manager
from src.infrastructure.messaging.broker import broker, payments_exchange
from src.infrastructure.persistence.payment.repositories import SqlAlchemyPaymentRepository

messaging_settings = get_settings().messaging
logger = logging.getLogger(__name__)


class OutboxPublisher(BackgroundService):
    """Publish pending outbox events to the message broker."""

    _task: asyncio.Task[None] | None = None
    _connected: bool = False
    _running: bool = False

    async def start(self) -> None:
        logger.info("Starting outbox publisher")
        self._running = True
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        logger.info("Stopping outbox publisher")
        self._running = False
        if self._task:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
        if self._connected:
            await broker.close()
            self._connected = False

    async def _run(self) -> None:
        sessionmaker = get_database_manager().get_sessionmaker()
        while self._running:
            if not self._connected:
                try:
                    await broker.connect()
                    self._connected = True
                except Exception:
                    logger.exception("Failed to connect outbox publisher to RabbitMQ")
                    await asyncio.sleep(messaging_settings.outbox_poll_interval_seconds)
                    continue

            async with sessionmaker() as session:
                await self._publish_batch(session)
            await asyncio.sleep(messaging_settings.outbox_poll_interval_seconds)

    @staticmethod
    async def _publish_batch(session: AsyncSession) -> None:
        repository = SqlAlchemyPaymentRepository(session)
        events = await payment_use_cases.get_pending_outbox_events(
            repository,
            limit=messaging_settings.outbox_batch_size,
        )
        for event in events:
            try:
                await broker.publish(
                    dict(event.payload),
                    exchange=payments_exchange,
                    routing_key=event.topic,
                )
                await payment_use_cases.mark_outbox_published(repository, event.id)
            except Exception as exc:
                await payment_use_cases.mark_outbox_failed(repository, event.id, str(exc))
