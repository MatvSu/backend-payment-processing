import json
from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    JsonValue,
    field_validator,
)

from src.domain.payments.constants import Currency, PaymentStatus


class CreatePaymentRequest(BaseModel):
    amount: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
    currency: Currency
    description: str
    metadata: dict[str, JsonValue]
    webhook_url: HttpUrl

    @field_validator("metadata")
    @classmethod
    def validate_metadata(
        cls, metadata: dict[str, JsonValue]
    ) -> dict[str, JsonValue]:
        json.dumps(metadata, allow_nan=False)
        return metadata


class PaymentAcceptedResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    payment_id: UUID
    status: PaymentStatus
    created_at: datetime


class PaymentDetailResponse(PaymentAcceptedResponse):
    amount: Decimal
    currency: Currency
    description: str
    metadata: dict[str, JsonValue]
    idempotency_key: str
    webhook_url: HttpUrl
    processed_at: datetime | None
