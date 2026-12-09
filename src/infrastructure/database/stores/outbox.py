from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.events import PaymentCreated
from src.infrastructure.database.tables import OutboxRow
from src.infrastructure.messaging.rabbit import EVENTS, NEW_QUEUE


class SqlAlchemyOutboxStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, event: PaymentCreated) -> None:
        self.session.add(
            OutboxRow(
                id=event.event_id,
                exchange=EVENTS.name,
                routing_key=NEW_QUEUE.name,
                payload={
                    "event_id": str(event.event_id),
                    "event_type": NEW_QUEUE.name,
                    "payment_id": str(event.payment_id),
                    "occurred_at": event.occurred_at.isoformat(),
                },
                created_at=event.occurred_at,
                next_attempt_at=event.occurred_at,
            )
        )
