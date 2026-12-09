from uuid import UUID

from src.application.base_interactor import Interactor
from src.application.dto.payments import PaymentByIdDTO
from src.application.exceptions import PaymentNotFoundError
from src.application.interfaces.provider import PaymentGateway, PaymentWebhook
from src.application.interfaces.repositories import PaymentRepository
from src.domain.payments.constants import PaymentStatus
from src.domain.payments.payment import Payment
from src.domain.uow import UnitOfWork


class ProcessPayment(Interactor):
    def __init__(
        self,
        uow: UnitOfWork,
        payments: PaymentRepository,
        gateway: PaymentGateway,
        webhook: PaymentWebhook,
    ) -> None:
        self.uow = uow
        self.payments = payments
        self.gateway = gateway
        self.webhook = webhook

    async def __call__(self, *, dto: PaymentByIdDTO) -> None:
        try:
            payment = await self._lock_payment(dto.payment_id)
            if payment.status is PaymentStatus.PENDING:
                payment.complete(succeeded=await self.gateway.process())
                await self.uow.commit()
                payment = await self._lock_payment(dto.payment_id)

            if payment.webhook_delivered_at is None:
                await self.webhook.send(payment)
                payment.mark_webhook_delivered()
            await self.uow.commit()
        except Exception:
            await self.uow.rollback()
            raise

    async def _lock_payment(self, payment_id: UUID) -> Payment:
        payment = await self.payments.get_for_update(payment_id)
        if payment is None:
            raise PaymentNotFoundError(payment_id)
        return payment
