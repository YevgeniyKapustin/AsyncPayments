import uuid

from src.application.payment.commands import CreatePaymentCommand
from src.application.payment.ports import PaymentRepository
from src.domain.payment.entities import OutboxEvent, Payment
from src.domain.payment.enums import PaymentStatus


async def get_payment(
    repository: PaymentRepository,
    payment_id: uuid.UUID,
) -> Payment | None:
    return await repository.get_by_id(payment_id)


async def get_payment_by_idempotency_key(
    repository: PaymentRepository,
    idempotency_key: str,
) -> Payment | None:
    return await repository.get_by_idempotency_key(idempotency_key)


async def create_payment(
    repository: PaymentRepository,
    command: CreatePaymentCommand,
    topic: str,
) -> Payment:
    existing_payment = await repository.get_by_idempotency_key(command.idempotency_key)
    if existing_payment is not None:
        return existing_payment

    return await repository.create_with_outbox(
        command,
        topic,
        {
            "idempotency_key": command.idempotency_key,
            "webhook_url": command.webhook_url,
        },
    )


async def update_payment_status(
    repository: PaymentRepository,
    payment_id: uuid.UUID,
    status: PaymentStatus,
) -> Payment | None:
    return await repository.update_status(payment_id, status)


async def get_pending_outbox_events(
    repository: PaymentRepository,
    *,
    limit: int,
) -> list[OutboxEvent]:
    return await repository.get_pending_outbox_events(limit)


async def mark_outbox_published(repository: PaymentRepository, event_id: int) -> None:
    await repository.mark_outbox_published(event_id)


async def mark_outbox_failed(repository: PaymentRepository, event_id: int, error: str) -> None:
    await repository.mark_outbox_failed(event_id, error)
