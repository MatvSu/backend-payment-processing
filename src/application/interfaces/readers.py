from typing import Protocol
from uuid import UUID

from src.application.dto.payments import PaymentDetailDTO


class PaymentReader(Protocol):
    async def read_payment(self, *, payment_id: UUID) -> PaymentDetailDTO: ...
