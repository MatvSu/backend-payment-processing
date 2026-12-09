import asyncio

import httpx

from src.domain.payments.payment import Payment


class HttpPaymentWebhook:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def send(self, payment: Payment) -> None:
        assert payment.processed_at is not None
        payment_id = str(payment.id)
        async with (
            asyncio.timeout(5),
            self.client.stream(
                "POST",
                payment.webhook_url,
                json={
                    "payment_id": payment_id,
                    "status": payment.status.value,
                    "amount": str(payment.amount),
                    "currency": payment.currency.value,
                    "processed_at": payment.processed_at.isoformat(),
                },
                headers={"Idempotency-Key": payment_id},
            ) as response,
        ):
            response.raise_for_status()
