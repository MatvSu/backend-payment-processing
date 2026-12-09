from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.payments.constants import Currency, PaymentStatus
from src.domain.payments.payment import Payment
from src.domain.uow import Mapper
from src.infrastructure.database.tables import PaymentRow


def payment_entity(row: PaymentRow) -> Payment:
    return Payment(
        id=row.id,
        amount=row.amount,
        currency=Currency(row.currency),
        description=row.description,
        metadata=row.metadata_,
        idempotency_key=row.idempotency_key,
        webhook_url=row.webhook_url,
        created_at=row.created_at,
        status=PaymentStatus(row.status),
        processed_at=row.processed_at,
        webhook_delivered_at=row.webhook_delivered_at,
    )


class PaymentMapper(Mapper[Payment]):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def insert(self, entity: Payment) -> None:
        self.session.add(
            PaymentRow(
                id=entity.id,
                amount=entity.amount,
                currency=entity.currency.value,
                description=entity.description,
                metadata_=entity.metadata,
                status=entity.status.value,
                idempotency_key=entity.idempotency_key,
                webhook_url=entity.webhook_url,
                created_at=entity.created_at,
                processed_at=entity.processed_at,
                webhook_delivered_at=entity.webhook_delivered_at,
            )
        )

    async def update(self, entity: Payment) -> None:
        row = await self.session.get(PaymentRow, entity.id)
        if row is None:
            raise RuntimeError("Payment disappeared during update")
        row.status = entity.status.value
        row.processed_at = entity.processed_at
        row.webhook_delivered_at = entity.webhook_delivered_at

    async def delete(self, entity: Payment) -> None:
        row = await self.session.get(PaymentRow, entity.id)
        if row is not None:
            await self.session.delete(row)
