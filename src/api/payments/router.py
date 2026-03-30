from fastapi import APIRouter, Depends, status

from src.api.payments.dependencies import (
    get_idempotency_key,
    get_payment_or_404,
    get_payment_repository,
)
from src.api.payments.schemas import (
    PaymentAcceptedResponse,
    PaymentCreateRequest,
    PaymentResponse,
)
from src.application.payment import use_cases as payment_use_cases
from src.application.payment.commands import CreatePaymentCommand
from src.application.payment.ports import PaymentRepository
from src.auth.dependencies import require_api_key
from src.bootstrap.config import get_settings
from src.domain.payment.constants import PAYMENTS_PREFIX, PAYMENTS_TAG
from src.domain.payment.entities import Payment

messaging_settings = get_settings().messaging

router = APIRouter(
    prefix=PAYMENTS_PREFIX,
    tags=[PAYMENTS_TAG],
    dependencies=[Depends(require_api_key)],
)


@router.get(
    "/{payment_id}",
    response_model=PaymentResponse,
    summary="Get payment",
    description="Return current payment state and stored request details.",
)
async def get_payment(payment: Payment = Depends(get_payment_or_404)) -> PaymentResponse:
    return PaymentResponse.model_validate(payment)


@router.post(
    "",
    response_model=PaymentAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Create payment",
    description="Accept a payment request and enqueue it for asynchronous processing.",
)
async def create_payment(
    payload: PaymentCreateRequest,
    idempotency_key: str = Depends(get_idempotency_key),
    repository: PaymentRepository = Depends(get_payment_repository),
) -> PaymentAcceptedResponse:
    payment = await payment_use_cases.create_payment(
        repository,
        CreatePaymentCommand(
            amount=payload.amount,
            currency=payload.currency,
            description=payload.description,
            metadata=payload.metadata,
            webhook_url=str(payload.webhook_url),
            idempotency_key=idempotency_key,
        ),
        messaging_settings.payments_routing_key,
    )
    return PaymentAcceptedResponse(
        payment_id=payment.id,
        status=payment.status,
        created_at=payment.created_at,
    )
