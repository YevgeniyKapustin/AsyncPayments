from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException

from src.api.payments.dependencies import get_idempotency_key, get_payment_or_404
from src.application.payment import use_cases as payment_use_cases
from src.application.payment.commands import CreatePaymentCommand
from src.auth.dependencies import require_api_key
from src.domain.payment.entities import OutboxEvent, Payment
from src.domain.payment.enums import Currency, OutboxStatus, PaymentStatus


def build_payment(
    *,
    payment_id=None,
    status: PaymentStatus = PaymentStatus.pending,
    idempotency_key: str = "payment-001",
) -> Payment:
    return Payment(
        id=payment_id or uuid4(),
        amount=Decimal("100.50"),
        currency=Currency.RUB,
        description="Order #42",
        metadata={"order_id": 42},
        status=status,
        idempotency_key=idempotency_key,
        webhook_url="https://example.com/webhook",
        created_at=datetime(2026, 3, 29, 12, 0, tzinfo=UTC),
        processed_at=None,
    )


def build_outbox_event() -> OutboxEvent:
    return OutboxEvent(
        id=1,
        aggregate_id=uuid4(),
        topic="payments.new",
        payload={"payment_id": str(uuid4())},
        status=OutboxStatus.pending,
        attempts=0,
        last_error=None,
        created_at=datetime(2026, 3, 29, 12, 0, tzinfo=UTC),
        published_at=None,
    )


class FakePaymentRepository:
    def __init__(self) -> None:
        self.payment: Payment | None = None
        self.outbox_events: list[OutboxEvent] = []
        self.created_with_outbox_calls: list[tuple[CreatePaymentCommand, str, dict]] = []
        self.updated_status_calls: list[tuple] = []
        self.published_event_ids: list[int] = []
        self.failed_events: list[tuple[int, str]] = []

    async def get_by_id(self, payment_id):
        if self.payment and self.payment.id == payment_id:
            return self.payment
        return None

    async def get_by_idempotency_key(self, idempotency_key):
        if self.payment and self.payment.idempotency_key == idempotency_key:
            return self.payment
        return None

    async def create_with_outbox(self, command, topic, payload):
        self.created_with_outbox_calls.append((command, topic, payload))
        self.payment = build_payment(idempotency_key=command.idempotency_key)
        return self.payment

    async def update_status(self, payment_id, status):
        self.updated_status_calls.append((payment_id, status))
        if self.payment and self.payment.id == payment_id:
            self.payment = Payment(
                id=self.payment.id,
                amount=self.payment.amount,
                currency=self.payment.currency,
                description=self.payment.description,
                metadata=self.payment.metadata,
                status=status,
                idempotency_key=self.payment.idempotency_key,
                webhook_url=self.payment.webhook_url,
                created_at=self.payment.created_at,
                processed_at=datetime(2026, 3, 29, 12, 5, tzinfo=UTC),
            )
            return self.payment
        return None

    async def get_pending_outbox_events(self, limit):
        return self.outbox_events[:limit]

    async def mark_outbox_published(self, event_id):
        self.published_event_ids.append(event_id)

    async def mark_outbox_failed(self, event_id, error):
        self.failed_events.append((event_id, error))


@pytest.mark.asyncio
async def test_create_payment_returns_existing_payment_for_duplicate_idempotency_key():
    repository = FakePaymentRepository()
    existing_payment = build_payment(idempotency_key="duplicate-key")
    repository.payment = existing_payment

    payment = await payment_use_cases.create_payment(
        repository,
        CreatePaymentCommand(
            amount=Decimal("100.50"),
            currency=Currency.RUB,
            description="Order #42",
            metadata={"order_id": 42},
            webhook_url="https://example.com/webhook",
            idempotency_key="duplicate-key",
        ),
        "payments.new",
    )

    assert payment == existing_payment
    assert repository.created_with_outbox_calls == []


@pytest.mark.asyncio
async def test_create_payment_creates_outbox_payload_for_new_payment():
    repository = FakePaymentRepository()

    payment = await payment_use_cases.create_payment(
        repository,
        CreatePaymentCommand(
            amount=Decimal("100.50"),
            currency=Currency.RUB,
            description="Order #42",
            metadata={"order_id": 42},
            webhook_url="https://example.com/webhook",
            idempotency_key="new-key",
        ),
        "payments.new",
    )

    assert payment.idempotency_key == "new-key"
    assert repository.created_with_outbox_calls == [
        (
            CreatePaymentCommand(
                amount=Decimal("100.50"),
                currency=Currency.RUB,
                description="Order #42",
                metadata={"order_id": 42},
                webhook_url="https://example.com/webhook",
                idempotency_key="new-key",
            ),
            "payments.new",
            {
                "idempotency_key": "new-key",
                "webhook_url": "https://example.com/webhook",
            },
        )
    ]


@pytest.mark.asyncio
async def test_update_and_outbox_use_cases_delegate_to_repository():
    repository = FakePaymentRepository()
    repository.payment = build_payment()
    repository.outbox_events = [build_outbox_event()]

    updated_payment = await payment_use_cases.update_payment_status(
        repository,
        repository.payment.id,
        PaymentStatus.succeeded,
    )
    pending_events = await payment_use_cases.get_pending_outbox_events(repository, limit=10)
    await payment_use_cases.mark_outbox_published(repository, 1)
    await payment_use_cases.mark_outbox_failed(repository, 2, "boom")

    assert updated_payment is not None
    assert updated_payment.status == PaymentStatus.succeeded
    assert len(pending_events) == 1
    assert repository.published_event_ids == [1]
    assert repository.failed_events == [(2, "boom")]


@pytest.mark.asyncio
async def test_require_api_key_accepts_valid_value():
    await require_api_key("secret-api-key")


@pytest.mark.asyncio
async def test_require_api_key_rejects_invalid_value():
    with pytest.raises(HTTPException) as error:
        await require_api_key("wrong-key")

    assert error.value.status_code == 401
    assert error.value.detail == "Invalid API key"


@pytest.mark.asyncio
async def test_get_payment_or_404_raises_when_payment_is_missing():
    repository = FakePaymentRepository()

    with pytest.raises(HTTPException) as error:
        await get_payment_or_404(uuid4(), repository)

    assert error.value.status_code == 404
    assert error.value.detail == "Payment not found"


@pytest.mark.asyncio
async def test_get_payment_or_404_returns_payment_when_found():
    repository = FakePaymentRepository()
    repository.payment = build_payment()

    payment = await get_payment_or_404(repository.payment.id, repository)

    assert payment == repository.payment


@pytest.mark.asyncio
async def test_get_idempotency_key_returns_header_value():
    assert await get_idempotency_key("payment-001") == "payment-001"
