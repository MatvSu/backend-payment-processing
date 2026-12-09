from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.application.dto.payments import PaymentDetailDTO
from src.application.exceptions import PaymentNotFoundError
from src.domain.payments.constants import Currency, PaymentStatus
from src.infrastructure.database.tables import PaymentRow


class SqlAlchemyPaymentReader:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def read_payment(self, *, payment_id: UUID) -> PaymentDetailDTO:
        row = await self.session.get(PaymentRow, payment_id)
        if row is None:
            raise PaymentNotFoundError(payment_id)
        return PaymentDetailDTO(
            payment_id=row.id,
            status=PaymentStatus(row.status),
            created_at=row.created_at,
            amount=row.amount,
            currency=Currency(row.currency),
            description=row.description,
            metadata=row.metadata_,
            webhook_url=row.webhook_url,
            idempotency_key=row.idempotency_key,
            processed_at=row.processed_at,
        )
