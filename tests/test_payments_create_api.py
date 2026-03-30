from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from src.api.payments.dependencies import get_payment_repository
from src.domain.payment.entities import Payment
from src.domain.payment.enums import Currency, PaymentStatus
from src.main import app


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


class CreatePaymentRepositoryStub:
    def __init__(self, existing_payment: Payment | None = None) -> None:
        self.existing_payment = existing_payment
        self.created_payment = build_payment(idempotency_key="new-payment")

    async def get_by_id(self, payment_id):
        return None

    async def get_by_idempotency_key(self, idempotency_key):
        if self.existing_payment and self.existing_payment.idempotency_key == idempotency_key:
            return self.existing_payment
        return None

    async def create_with_outbox(self, command, topic, payload):
        self.created_payment = Payment(
            id=self.created_payment.id,
            amount=command.amount,
            currency=command.currency,
            description=command.description,
            metadata=command.metadata,
            status=PaymentStatus.pending,
            idempotency_key=command.idempotency_key,
            webhook_url=command.webhook_url,
            created_at=self.created_payment.created_at,
            processed_at=None,
        )
        return self.created_payment

    async def update_status(self, payment_id, status):
        return None

    async def get_pending_outbox_events(self, limit):
        return []

    async def mark_outbox_published(self, event_id):
        return None

    async def mark_outbox_failed(self, event_id, error):
        return None


@pytest.mark.asyncio
async def test_create_payment_returns_accepted_response(client):
    repository = CreatePaymentRepositoryStub()

    app.dependency_overrides[get_payment_repository] = lambda: repository

    response = await client.post(
        "/api/v1/payments",
        headers={
            "X-API-Key": "secret-api-key",
            "Idempotency-Key": "new-payment",
        },
        json={
            "amount": "100.50",
            "currency": "RUB",
            "description": "Order #42",
            "metadata": {"order_id": 42},
            "webhook_url": "https://example.com/webhook",
        },
    )

    app.dependency_overrides.clear()

    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    assert response.json()["payment_id"] == str(repository.created_payment.id)


@pytest.mark.asyncio
async def test_create_payment_returns_existing_payment_for_same_idempotency_key(client):
    existing_payment = build_payment(idempotency_key="existing-key")
    repository = CreatePaymentRepositoryStub(existing_payment=existing_payment)

    app.dependency_overrides[get_payment_repository] = lambda: repository

    response = await client.post(
        "/api/v1/payments",
        headers={
            "X-API-Key": "secret-api-key",
            "Idempotency-Key": "existing-key",
        },
        json={
            "amount": "100.50",
            "currency": "RUB",
            "description": "Order #42",
            "metadata": {"order_id": 42},
            "webhook_url": "https://example.com/webhook",
        },
    )

    app.dependency_overrides.clear()

    assert response.status_code == 202
    assert response.json()["payment_id"] == str(existing_payment.id)
    assert response.json()["status"] == existing_payment.status.value
