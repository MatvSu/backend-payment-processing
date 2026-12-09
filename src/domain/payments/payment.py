from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from src.domain.base_domain_object import DomainObject
from src.domain.payments.constants import Currency, PaymentStatus


@dataclass
class Payment(DomainObject):
    id: UUID
    amount: Decimal
    currency: Currency
    description: str
    metadata: dict[str, object]
    idempotency_key: str
    webhook_url: str
    created_at: datetime
    status: PaymentStatus = PaymentStatus.PENDING
    processed_at: datetime | None = None
    webhook_delivered_at: datetime | None = None

    @classmethod
    def new(
        cls,
        *,
        amount: Decimal,
        currency: Currency,
        description: str,
        metadata: dict[str, object],
        idempotency_key: str,
        webhook_url: str,
    ) -> "Payment":
        if not amount.is_finite() or amount <= 0:
            raise ValueError("The payment amount must be finite and positive")
        payment = cls(
            id=uuid4(),
            amount=amount,
            currency=currency,
            description=description,
            metadata=metadata,
            idempotency_key=idempotency_key,
            webhook_url=webhook_url,
            created_at=datetime.now(UTC),
        )
        payment._mark_new()
        return payment

    def complete(self, *, succeeded: bool) -> None:
        if self.status is not PaymentStatus.PENDING:
            raise ValueError("The payment has already been processed")
        self.status = (
            PaymentStatus.SUCCEEDED if succeeded else PaymentStatus.FAILED
        )
        self.processed_at = datetime.now(UTC)
        self._mark_dirty()

    def mark_webhook_delivered(self) -> None:
        if (
            self.status is PaymentStatus.PENDING
            or self.webhook_delivered_at is not None
        ):
            raise ValueError(
                "The webhook can only be marked delivered "
                "for a finished payment once"
            )
        self.webhook_delivered_at = datetime.now(UTC)
        self._mark_dirty()
