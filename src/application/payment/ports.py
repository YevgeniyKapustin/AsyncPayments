import uuid
from abc import ABC, abstractmethod
from typing import Any

from src.application.payment.commands import CreatePaymentCommand
from src.domain.payment.entities import OutboxEvent, Payment
from src.domain.payment.enums import PaymentStatus


class PaymentRepository(ABC):
    @abstractmethod
    async def get_by_id(self, payment_id: uuid.UUID) -> Payment | None:
        """Return a payment by its identifier."""

    @abstractmethod
    async def get_by_idempotency_key(self, idempotency_key: str) -> Payment | None:
        """Return a payment by idempotency key."""

    @abstractmethod
    async def create_with_outbox(
        self,
        command: CreatePaymentCommand,
        topic: str,
        payload: dict[str, Any],
    ) -> Payment:
        """Create a payment together with the corresponding outbox event."""

    @abstractmethod
    async def update_status(
        self,
        payment_id: uuid.UUID,
        status: PaymentStatus,
    ) -> Payment | None:
        """Update payment status and return the updated entity."""

    @abstractmethod
    async def get_pending_outbox_events(self, limit: int) -> list[OutboxEvent]:
        """Return pending outbox events."""

    @abstractmethod
    async def mark_outbox_published(self, event_id: int) -> None:
        """Mark an outbox event as published."""

    @abstractmethod
    async def mark_outbox_failed(self, event_id: int, error: str) -> None:
        """Mark an outbox event as failed."""
