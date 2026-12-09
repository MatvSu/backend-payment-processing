from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class PaymentCreated:
    event_id: UUID
    payment_id: UUID
    occurred_at: datetime
