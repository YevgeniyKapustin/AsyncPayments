import uuid
from datetime import datetime

from pydantic import HttpUrl

from src.api.schemas import ApiSchema


class PaymentProcessMessage(ApiSchema):
    payment_id: uuid.UUID
    idempotency_key: str
    webhook_url: HttpUrl
    processed_at: datetime | None = None
