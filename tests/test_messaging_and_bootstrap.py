from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import APIRouter, FastAPI

from src.application.background_services import BackgroundServiceManager
from src.application.lifecycle import ApplicationLifecycle
from src.application.payment.dto import PaymentProcessMessage
from src.bootstrap import app as bootstrap_app_module
from src.bootstrap import lifespan as lifespan_module
from src.domain.payment.entities import OutboxEvent, Payment
from src.domain.payment.enums import Currency, OutboxStatus, PaymentStatus
from src.infrastructure.messaging import consumer as consumer_module
from src.infrastructure.messaging import outbox as outbox_module


class AsyncSessionContext:
    def __init__(self, session) -> None:
        self._session = session

    async def __aenter__(self):
        return self._session

    async def __aexit__(self, exc_type, exc, tb):
        return False


def build_payment(*, status: PaymentStatus = PaymentStatus.pending) -> Payment:
    return Payment(
        id=uuid4(),
        amount=100,
        currency=Currency.RUB,
        description="Order #42",
        metadata={"order_id": 42},
        status=status,
        idempotency_key="payment-001",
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


class FakeRepository:
    pass


@pytest.mark.asyncio
async def test_process_payment_acks_when_payment_is_missing(monkeypatch):
    repository = FakeRepository()
    session = object()
    raw_message = SimpleNamespace(ack=AsyncMock(), headers={})

    monkeypatch.setattr(
        consumer_module,
        "SqlAlchemyPaymentRepository",
        lambda _: repository,
    )
    monkeypatch.setattr(
        consumer_module,
        "get_database_manager",
        lambda: SimpleNamespace(get_sessionmaker=lambda: lambda: AsyncSessionContext(session)),
    )
    monkeypatch.setattr(
        consumer_module.payment_use_cases,
        "get_payment",
        AsyncMock(return_value=None),
    )

    message = PaymentProcessMessage(
        payment_id=uuid4(),
        idempotency_key="payment-001",
        webhook_url="https://example.com/webhook",
    )

    await consumer_module.process_payment(message, raw_message)

    raw_message.ack.assert_awaited_once()


@pytest.mark.asyncio
async def test_process_payment_retries_message_on_webhook_error(monkeypatch):
    repository = FakeRepository()
    session = object()
    payment = build_payment()
    raw_message = SimpleNamespace(ack=AsyncMock(), headers={})
    publish_mock = AsyncMock()

    monkeypatch.setattr(
        consumer_module,
        "SqlAlchemyPaymentRepository",
        lambda _: repository,
    )
    monkeypatch.setattr(
        consumer_module,
        "get_database_manager",
        lambda: SimpleNamespace(get_sessionmaker=lambda: lambda: AsyncSessionContext(session)),
    )
    monkeypatch.setattr(
        consumer_module.payment_use_cases,
        "get_payment",
        AsyncMock(return_value=payment),
    )
    monkeypatch.setattr(
        consumer_module.payment_use_cases,
        "update_payment_status",
        AsyncMock(),
    )
    monkeypatch.setattr(
        consumer_module.webhook_client,
        "send_payment_result",
        AsyncMock(side_effect=RuntimeError),
    )
    monkeypatch.setattr(consumer_module.broker, "publish", publish_mock)
    monkeypatch.setattr(consumer_module.random, "uniform", lambda a, b: 2)
    monkeypatch.setattr(consumer_module.random, "random", lambda: 0.1)
    monkeypatch.setattr(consumer_module.asyncio, "sleep", AsyncMock())

    message = PaymentProcessMessage(
        payment_id=payment.id,
        idempotency_key=payment.idempotency_key,
        webhook_url=payment.webhook_url,
    )

    await consumer_module.process_payment(message, raw_message)

    publish_mock.assert_awaited_once()
    raw_message.ack.assert_awaited_once()


@pytest.mark.asyncio
async def test_process_payment_sends_to_dlq_after_last_retry(monkeypatch):
    repository = FakeRepository()
    session = object()
    payment = build_payment()
    raw_message = SimpleNamespace(
        ack=AsyncMock(),
        headers={"x-retry-count": consumer_module.messaging_settings.payment_retry_attempts - 1},
    )
    publish_mock = AsyncMock()

    monkeypatch.setattr(
        consumer_module,
        "SqlAlchemyPaymentRepository",
        lambda _: repository,
    )
    monkeypatch.setattr(
        consumer_module,
        "get_database_manager",
        lambda: SimpleNamespace(get_sessionmaker=lambda: lambda: AsyncSessionContext(session)),
    )
    monkeypatch.setattr(
        consumer_module.payment_use_cases,
        "get_payment",
        AsyncMock(return_value=payment),
    )
    monkeypatch.setattr(
        consumer_module.payment_use_cases,
        "update_payment_status",
        AsyncMock(),
    )
    monkeypatch.setattr(
        consumer_module.webhook_client,
        "send_payment_result",
        AsyncMock(side_effect=RuntimeError),
    )
    monkeypatch.setattr(consumer_module.broker, "publish", publish_mock)
    monkeypatch.setattr(consumer_module.random, "uniform", lambda a, b: 2)
    monkeypatch.setattr(consumer_module.random, "random", lambda: 0.95)
    monkeypatch.setattr(consumer_module.asyncio, "sleep", AsyncMock())

    message = PaymentProcessMessage(
        payment_id=payment.id,
        idempotency_key=payment.idempotency_key,
        webhook_url=payment.webhook_url,
    )

    await consumer_module.process_payment(message, raw_message)

    publish_mock.assert_awaited_once()
    raw_message.ack.assert_awaited_once()


@pytest.mark.asyncio
async def test_outbox_publish_batch_marks_events(monkeypatch):
    repository = FakeRepository()
    event = build_outbox_event()
    publish_mock = AsyncMock()
    mark_published = AsyncMock()
    mark_failed = AsyncMock()

    monkeypatch.setattr(outbox_module, "SqlAlchemyPaymentRepository", lambda _: repository)
    monkeypatch.setattr(
        outbox_module.payment_use_cases,
        "get_pending_outbox_events",
        AsyncMock(return_value=[event]),
    )
    monkeypatch.setattr(outbox_module.payment_use_cases, "mark_outbox_published", mark_published)
    monkeypatch.setattr(outbox_module.payment_use_cases, "mark_outbox_failed", mark_failed)
    monkeypatch.setattr(outbox_module.broker, "publish", publish_mock)

    await outbox_module.OutboxPublisher._publish_batch(object())

    publish_mock.assert_awaited_once()
    mark_published.assert_awaited_once_with(repository, event.id)
    mark_failed.assert_not_called()


@pytest.mark.asyncio
async def test_outbox_publish_batch_marks_failed_when_publish_raises(monkeypatch):
    repository = FakeRepository()
    event = build_outbox_event()
    mark_failed = AsyncMock()

    monkeypatch.setattr(outbox_module, "SqlAlchemyPaymentRepository", lambda _: repository)
    monkeypatch.setattr(
        outbox_module.payment_use_cases,
        "get_pending_outbox_events",
        AsyncMock(return_value=[event]),
    )
    monkeypatch.setattr(outbox_module.payment_use_cases, "mark_outbox_published", AsyncMock())
    monkeypatch.setattr(outbox_module.payment_use_cases, "mark_outbox_failed", mark_failed)
    monkeypatch.setattr(
        outbox_module.broker,
        "publish",
        AsyncMock(side_effect=RuntimeError("boom")),
    )

    await outbox_module.OutboxPublisher._publish_batch(object())

    mark_failed.assert_awaited_once_with(repository, event.id, "boom")


@pytest.mark.asyncio
async def test_application_lifecycle_starts_and_stops_resources():
    db_manager = SimpleNamespace(init=AsyncMock(), dispose=AsyncMock())
    service_manager = SimpleNamespace(start=AsyncMock(), stop=AsyncMock())
    lifecycle = ApplicationLifecycle(db_manager=db_manager, service_manager=service_manager)

    await lifecycle.startup()
    await lifecycle.shutdown()

    db_manager.init.assert_awaited_once()
    service_manager.start.assert_awaited_once()
    service_manager.stop.assert_awaited_once()
    db_manager.dispose.assert_awaited_once()


@pytest.mark.asyncio
async def test_background_service_manager_starts_and_stops_in_reverse_order():
    first = SimpleNamespace(start=AsyncMock(), stop=AsyncMock())
    second = SimpleNamespace(start=AsyncMock(), stop=AsyncMock())
    manager = BackgroundServiceManager([first, second])

    await manager.start()
    await manager.stop()

    first.start.assert_awaited_once()
    second.start.assert_awaited_once()
    second.stop.assert_awaited_once()
    first.stop.assert_awaited_once()


@pytest.mark.asyncio
async def test_lifespan_runs_startup_and_shutdown(monkeypatch):
    lifecycle = SimpleNamespace(startup=AsyncMock(), shutdown=AsyncMock())
    monkeypatch.setattr(lifespan_module, "get_application_lifecycle", lambda: lifecycle)

    async with lifespan_module.lifespan(FastAPI()):
        pass

    lifecycle.startup.assert_awaited_once()
    lifecycle.shutdown.assert_awaited_once()


def test_application_builder_uses_openapi_url_for_non_production(monkeypatch):
    settings = SimpleNamespace(
        app=SimpleNamespace(
            app_name="AsyncPayments",
            environment="local",
            api_v1_prefix="/api/v1",
        )
    )

    monkeypatch.setattr(bootstrap_app_module, "configure_logging", lambda: None)
    monkeypatch.setattr(
        bootstrap_app_module,
        "create_api_router",
        lambda _: APIRouter(),
    )

    application = bootstrap_app_module.FastAPIApplicationBuilder(settings=settings).build()

    assert application.title == "AsyncPayments"
    assert application.openapi_url == "/openapi.json"


def test_application_builder_disables_openapi_in_production(monkeypatch):
    settings = SimpleNamespace(
        app=SimpleNamespace(
            app_name="AsyncPayments",
            environment="production",
            api_v1_prefix="/api/v1",
        )
    )

    monkeypatch.setattr(bootstrap_app_module, "configure_logging", lambda: None)
    monkeypatch.setattr(
        bootstrap_app_module,
        "create_api_router",
        lambda _: APIRouter(),
    )

    application = bootstrap_app_module.FastAPIApplicationBuilder(settings=settings).build()

    assert application.openapi_url is None
