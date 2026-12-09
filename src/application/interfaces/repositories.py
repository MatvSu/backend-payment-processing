from typing import Protocol
from uuid import UUID

from src.domain.payments.payment import Payment


class PaymentRepository(Protocol):
    async def get_for_update(self, payment_id: UUID) -> Payment | None: ...

    async def get_for_creation(
        self, idempotency_key: str
    ) -> Payment | None: ...
