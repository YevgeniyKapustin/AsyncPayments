import asyncio
from datetime import UTC, datetime

import httpx

from src.application.payment.dto import PaymentProcessMessage
from src.bootstrap.config import get_settings
from src.domain.payment.enums import PaymentStatus

messaging_settings = get_settings().messaging


class WebhookDeliveryClient:
    """Deliver payment result notifications to external webhook endpoints."""

    async def send_payment_result(
        self,
        message: PaymentProcessMessage,
        payment_status: PaymentStatus,
    ) -> None:
        payload = {
            "payment_id": str(message.payment_id),
            "status": payment_status.value,
            "processed_at": datetime.now(UTC).isoformat(),
        }
        timeout = httpx.Timeout(messaging_settings.webhook_timeout_seconds)
        async with httpx.AsyncClient(timeout=timeout) as client:
            for attempt in range(messaging_settings.payment_retry_attempts):
                try:
                    response = await client.post(str(message.webhook_url), json=payload)
                    response.raise_for_status()
                    return
                except Exception:
                    if attempt + 1 == messaging_settings.payment_retry_attempts:
                        raise
                    delay = messaging_settings.payment_retry_base_delay_seconds ** (attempt + 1)
                    await asyncio.sleep(delay)
