import asyncio
import random

from faststream import FastStream
from faststream.rabbit.annotations import RabbitMessage

from src.application.payment import use_cases as payment_use_cases
from src.application.payment.dto import PaymentProcessMessage
from src.bootstrap.config import get_settings
from src.domain.payment.enums import PaymentStatus
from src.infrastructure.db.engine import get_database_manager
from src.infrastructure.delivery.webhook import WebhookDeliveryClient
from src.infrastructure.messaging.broker import (
    broker,
    payments_dlx,
    payments_exchange,
    payments_queue,
)
from src.infrastructure.persistence.payment.repositories import SqlAlchemyPaymentRepository

messaging_settings = get_settings().messaging
app = FastStream(broker)
webhook_client = WebhookDeliveryClient()


@broker.subscriber(payments_queue, exchange=payments_exchange)
async def process_payment(message: PaymentProcessMessage, raw_message: RabbitMessage) -> None:
    sessionmaker = get_database_manager().get_sessionmaker()
    async with sessionmaker() as session:
        repository = SqlAlchemyPaymentRepository(session)
        payment = await payment_use_cases.get_payment(repository, message.payment_id)
        if payment is None or payment.status != PaymentStatus.pending:
            await raw_message.ack()
            return

        await asyncio.sleep(random.uniform(2, 5))
        payment_status = (
            PaymentStatus.succeeded if random.random() < 0.9 else PaymentStatus.failed
        )
        await payment_use_cases.update_payment_status(
            repository,
            message.payment_id,
            payment_status,
        )

        try:
            await webhook_client.send_payment_result(message, payment_status)
            await raw_message.ack()
        except Exception:
            headers = raw_message.headers or {}
            retry_count = int(headers.get("x-retry-count", 0))
            if retry_count >= messaging_settings.payment_retry_attempts - 1:
                await broker.publish(
                    message.model_dump(mode="json"),
                    exchange=payments_dlx,
                    routing_key=messaging_settings.payments_dlq,
                )
                await raw_message.ack()
                return

            delay = messaging_settings.payment_retry_base_delay_seconds ** (retry_count + 1)
            await asyncio.sleep(delay)
            retry_headers = dict(headers)
            retry_headers["x-retry-count"] = retry_count + 1
            await broker.publish(
                message.model_dump(mode="json"),
                exchange=payments_exchange,
                routing_key=messaging_settings.payments_routing_key,
                headers=retry_headers,
            )
            await raw_message.ack()
