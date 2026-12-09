from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from src.domain.payments.constants import Currency, PaymentStatus


@dataclass(frozen=True, slots=True)
class CreatePaymentDTO:
    amount: Decimal
    currency: Currency
    description: str
    metadata: dict[str, object]
    webhook_url: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class PaymentByIdDTO:
    payment_id: UUID


@dataclass(frozen=True, slots=True)
class PaymentAcceptedDTO:
    payment_id: UUID
    status: PaymentStatus
    created_at: datetime


@dataclass(frozen=True, slots=True)
class PaymentDetailDTO(PaymentAcceptedDTO):
    amount: Decimal
    currency: Currency
    description: str
    metadata: dict[str, object]
    webhook_url: str
    idempotency_key: str
    processed_at: datetime | None
