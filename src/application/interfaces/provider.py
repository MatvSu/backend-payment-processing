from typing import Protocol

from src.domain.payments.payment import Payment


class PaymentGateway(Protocol):
    async def process(self) -> bool: ...


class PaymentWebhook(Protocol):
    async def send(self, payment: Payment) -> None: ...
