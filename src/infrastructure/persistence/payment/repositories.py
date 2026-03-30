import uuid
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.payment.commands import CreatePaymentCommand
from src.application.payment.ports import PaymentRepository
from src.domain.payment.entities import OutboxEvent, Payment
from src.domain.payment.enums import OutboxStatus, PaymentStatus
from src.infrastructure.persistence.payment.models import OutboxEventModel, PaymentModel


def _to_payment_entity(model: PaymentModel) -> Payment:
    return Payment(
        id=model.id,
        amount=model.amount,
        currency=model.currency,
        description=model.description,
        metadata=model.metadata_json,
        status=model.status,
        idempotency_key=model.idempotency_key,
        webhook_url=model.webhook_url,
        created_at=model.created_at,
        processed_at=model.processed_at,
    )


def _to_outbox_entity(model: OutboxEventModel) -> OutboxEvent:
    return OutboxEvent(
        id=model.id,
        aggregate_id=model.aggregate_id,
        topic=model.topic,
        payload=model.payload,
        status=model.status,
        attempts=model.attempts,
        last_error=model.last_error,
        created_at=model.created_at,
        published_at=model.published_at,
    )


class SqlAlchemyPaymentRepository(PaymentRepository):
    """Persist and load payment data through SQLAlchemy."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, payment_id: uuid.UUID) -> Payment | None:
        model = cast(PaymentModel | None, await self._session.get(PaymentModel, payment_id))
        if model is None:
            return None
        return _to_payment_entity(model)

    async def get_by_idempotency_key(self, idempotency_key: str) -> Payment | None:
        stmt = select(PaymentModel).where(
            PaymentModel.idempotency_key == idempotency_key
        )
        model = cast(PaymentModel | None, await self._session.scalar(stmt))
        if model is None:
            return None
        return _to_payment_entity(model)

    async def create_with_outbox(
        self,
        command: CreatePaymentCommand,
        topic: str,
        payload: dict[str, Any],
    ) -> Payment:
        now = datetime.now(UTC)
        event_payload = dict(payload)
        payment_model = PaymentModel(
            amount=command.amount,
            currency=command.currency,
            description=command.description,
            metadata_json=command.metadata,
            status=PaymentStatus.pending,
            idempotency_key=command.idempotency_key,
            webhook_url=command.webhook_url,
            created_at=now,
        )
        self._session.add(payment_model)
        await self._session.flush()

        event_payload["payment_id"] = str(payment_model.id)
        outbox_model = OutboxEventModel(
            aggregate_id=payment_model.id,
            topic=topic,
            payload=event_payload,
            status=OutboxStatus.pending,
            created_at=now,
        )
        self._session.add(outbox_model)
        await self._session.commit()
        await self._session.refresh(payment_model)
        return _to_payment_entity(payment_model)

    async def update_status(
        self,
        payment_id: uuid.UUID,
        status: PaymentStatus,
    ) -> Payment | None:
        model = cast(PaymentModel | None, await self._session.get(PaymentModel, payment_id))
        if model is None:
            return None

        model.status = status
        model.processed_at = datetime.now(UTC)
        await self._session.commit()
        await self._session.refresh(model)
        return _to_payment_entity(model)

    async def get_pending_outbox_events(self, limit: int) -> list[OutboxEvent]:
        stmt = (
            select(OutboxEventModel)
            .where(OutboxEventModel.status == OutboxStatus.pending)
            .order_by(OutboxEventModel.id.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        result = await self._session.scalars(stmt)
        return [_to_outbox_entity(model) for model in result.all()]

    async def mark_outbox_published(self, event_id: int) -> None:
        model = cast(OutboxEventModel | None, await self._session.get(OutboxEventModel, event_id))
        if model is None:
            return

        model.status = OutboxStatus.published
        model.published_at = datetime.now(UTC)
        model.last_error = None
        await self._session.commit()

    async def mark_outbox_failed(self, event_id: int, error: str) -> None:
        model = cast(OutboxEventModel | None, await self._session.get(OutboxEventModel, event_id))
        if model is None:
            return

        model.attempts += 1
        model.last_error = error[:1000]
        if model.attempts >= 3:
            model.status = OutboxStatus.failed
        await self._session.commit()
