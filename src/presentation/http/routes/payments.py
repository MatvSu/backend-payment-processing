from typing import Annotated
from uuid import UUID

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Depends, Header, status

from src.application.dto.payments import CreatePaymentDTO
from src.application.interactors.payments.accept_payment_request import (
    AcceptPaymentRequest,
)
from src.application.interfaces.readers import PaymentReader
from src.presentation.http.auth import require_api_key
from src.presentation.http.dto.payments import (
    CreatePaymentRequest,
    PaymentAcceptedResponse,
    PaymentDetailResponse,
)

router = APIRouter(
    prefix="/api/v1/payments",
    dependencies=[Depends(require_api_key)],
    route_class=DishkaRoute,
)


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def create_payment(
    data: CreatePaymentRequest,
    idempotency_key: Annotated[
        str,
        Header(
            alias="Idempotency-Key", min_length=1, max_length=255, pattern=r"\S"
        ),
    ],
    accept_payment: FromDishka[AcceptPaymentRequest],
) -> PaymentAcceptedResponse:
    payment = await accept_payment(
        dto=CreatePaymentDTO(
            amount=data.amount,
            currency=data.currency,
            description=data.description,
            metadata=dict(data.metadata),
            webhook_url=str(data.webhook_url),
            idempotency_key=idempotency_key,
        )
    )
    return PaymentAcceptedResponse.model_validate(payment)


@router.get("/{payment_id}")
async def get_payment(
    payment_id: UUID, reader: FromDishka[PaymentReader]
) -> PaymentDetailResponse:
    payment = await reader.read_payment(payment_id=payment_id)
    return PaymentDetailResponse.model_validate(payment)
