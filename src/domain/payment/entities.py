import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from src.domain.payment.enums import Currency, OutboxStatus, PaymentStatus


@dataclass(slots=True)
class Payment:
    id: uuid.UUID
    amount: Decimal
    currency: Currency
    description: str
    metadata: dict[str, Any]
    status: PaymentStatus
    idempotency_key: str
    webhook_url: str
    created_at: datetime
    processed_at: datetime | None


@dataclass(slots=True)
class OutboxEvent:
    id: int
    aggregate_id: uuid.UUID
    topic: str
    payload: dict[str, Any]
    status: OutboxStatus
    attempts: int
    last_error: str | None
    created_at: datetime
    published_at: datetime | None
