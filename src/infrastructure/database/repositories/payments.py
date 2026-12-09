from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.payments.payment import Payment
from src.infrastructure.database.mappers.payments import payment_entity
from src.infrastructure.database.tables import PaymentRow


class SqlAlchemyPaymentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_for_update(self, payment_id: UUID) -> Payment | None:
        row = await self.session.get(
            PaymentRow, payment_id, with_for_update=True, populate_existing=True
        )
        return payment_entity(row) if row is not None else None

    async def get_for_creation(self, idempotency_key: str) -> Payment | None:
        # Serialize requests for the same key before the payment row exists.
        await self.session.execute(
            select(
                func.pg_advisory_xact_lock(
                    func.hashtextextended(idempotency_key, 0)
                )
            )
        )
        row = await self.session.scalar(
            select(PaymentRow).where(
                PaymentRow.idempotency_key == idempotency_key
            )
        )
        return payment_entity(row) if row is not None else None
