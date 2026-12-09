from typing import Protocol

from src.domain.events import PaymentCreated


class OutboxStore(Protocol):
    async def add(self, event: PaymentCreated) -> None: ...
