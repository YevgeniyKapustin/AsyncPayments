from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.api.payments.dependencies import get_payment_or_404
from src.infrastructure.db.engine import get_database_manager
from src.main import app


@pytest.mark.asyncio
async def test_rejects_request_without_valid_api_key(client):
    response = await client.get(
        f"/api/v1/payments/{uuid4()}",
        headers={"X-API-Key": "wrong-key"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid API key"


@pytest.mark.asyncio
async def test_returns_payment_details(client):
    fake_payment = SimpleNamespace(
        id=uuid4(),
        amount="100.50",
        currency="RUB",
        description="Order #42",
        metadata_json={"order_id": 42},
        status="pending",
        idempotency_key="payment-001",
        webhook_url="https://example.com/webhook",
        created_at=datetime(2026, 3, 29, 12, 0, tzinfo=UTC),
        processed_at=None,
    )

    async def override_payment_dependency():
        return fake_payment

    async def override_session():
        yield None

    app.dependency_overrides[get_payment_or_404] = override_payment_dependency
    app.dependency_overrides[get_database_manager().get_session] = override_session

    response = await client.get(
        f"/api/v1/payments/{fake_payment.id}",
        headers={"X-API-Key": "secret-api-key"},
    )

    app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["id"] == str(fake_payment.id)
    assert response.json()["status"] == "pending"


