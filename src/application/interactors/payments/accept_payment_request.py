from decimal import Decimal
from uuid import uuid4

from src.application.base_interactor import Interactor
from src.application.dto.payments import CreatePaymentDTO, PaymentAcceptedDTO
from src.application.exceptions import PaymentIdempotencyConflictError
from src.application.interfaces.repositories import PaymentRepository
from src.application.interfaces.stores import OutboxStore
from src.domain.events import PaymentCreated
from src.domain.payments.payment import Payment
from src.domain.uow import UnitOfWork


def same_json_value(left: object, right: object) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return Decimal(str(left)) == Decimal(str(right))
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(
            same_json_value(value, right[key]) for key, value in left.items()
        )
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(
            same_json_value(a, b) for a, b in zip(left, right, strict=True)
        )
    return left == right


class AcceptPaymentRequest(Interactor):
    def __init__(
        self, uow: UnitOfWork, payments: PaymentRepository, outbox: OutboxStore
    ) -> None:
        self.uow = uow
        self.payments = payments
        self.outbox = outbox

    async def __call__(self, *, dto: CreatePaymentDTO) -> PaymentAcceptedDTO:
        payment = await self.payments.get_for_creation(dto.idempotency_key)
        if payment is not None:
            if (
                payment.amount,
                payment.currency,
                payment.description,
                payment.webhook_url,
            ) != (
                dto.amount,
                dto.currency,
                dto.description,
                dto.webhook_url,
            ) or not same_json_value(payment.metadata, dto.metadata):
                raise PaymentIdempotencyConflictError
        else:
            payment = Payment.new(
                amount=dto.amount,
                currency=dto.currency,
                description=dto.description,
                metadata=dto.metadata,
                idempotency_key=dto.idempotency_key,
                webhook_url=dto.webhook_url,
            )
            await self.outbox.add(
                PaymentCreated(uuid4(), payment.id, payment.created_at)
            )

        await self.uow.commit()
        return PaymentAcceptedDTO(
            payment.id, payment.status, payment.created_at
        )
