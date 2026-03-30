import uuid

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.payment import use_cases as payment_use_cases
from src.application.payment.ports import PaymentRepository
from src.domain.payment.constants import PAYMENT_NOT_FOUND_DETAIL
from src.domain.payment.entities import Payment
from src.infrastructure.db.engine import get_database_manager
from src.infrastructure.persistence.payment.repositories import SqlAlchemyPaymentRepository


def get_payment_repository(
    session: AsyncSession = Depends(get_database_manager().get_session),
) -> PaymentRepository:
    return SqlAlchemyPaymentRepository(session)


async def get_idempotency_key(idempotency_key: str = Header(..., alias="Idempotency-Key")) -> str:
    return idempotency_key


async def get_payment_or_404(
    payment_id: uuid.UUID,
    repository: PaymentRepository = Depends(get_payment_repository),
) -> Payment:
    payment = await payment_use_cases.get_payment(repository, payment_id)
    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=PAYMENT_NOT_FOUND_DETAIL,
        )
    return payment
