from collections.abc import AsyncIterable

import httpx
from dishka import Provider, Scope, provide

from src.application.interfaces.provider import PaymentGateway, PaymentWebhook
from src.infrastructure.providers.gateway import SimulatedPaymentGateway
from src.infrastructure.providers.webhook import HttpPaymentWebhook


class ClientProvider(Provider):
    @provide(scope=Scope.APP)
    async def client(self) -> AsyncIterable[httpx.AsyncClient]:
        async with httpx.AsyncClient(
            follow_redirects=False, trust_env=False, timeout=5
        ) as client:
            yield client

    gateway = provide(
        SimulatedPaymentGateway, provides=PaymentGateway, scope=Scope.APP
    )
    webhook = provide(
        HttpPaymentWebhook, provides=PaymentWebhook, scope=Scope.APP
    )
