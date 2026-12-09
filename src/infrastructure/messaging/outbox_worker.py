import asyncio
import logging
from datetime import UTC, datetime, timedelta

from faststream.rabbit import ExchangeType, RabbitBroker, RabbitExchange
from sqlalchemy import select

from src.infrastructure.database.session_factory import SessionFactory
from src.infrastructure.database.tables import OutboxRow
from src.infrastructure.messaging.rabbit import publish_confirmed

LOGGER = logging.getLogger(__name__)


async def publish_pending(
    broker: RabbitBroker, session_factory: SessionFactory
) -> bool:
    async with session_factory() as session, session.begin():
        row = await session.scalar(
            select(OutboxRow)
            .where(
                OutboxRow.published_at.is_(None),
                OutboxRow.next_attempt_at <= datetime.now(UTC),
            )
            .order_by(OutboxRow.next_attempt_at, OutboxRow.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if row is None:
            return False

        try:
            await publish_confirmed(
                broker,
                row.payload,
                exchange=RabbitExchange(
                    row.exchange, type=ExchangeType.TOPIC, durable=True
                ),
                routing_key=row.routing_key,
                message_id=str(row.id),
                correlation_id=row.payload["payment_id"],
            )
        except Exception as error:
            row.attempts += 1
            row.next_attempt_at = datetime.now(UTC) + timedelta(
                seconds=min(60, 2 ** min(row.attempts - 1, 6))
            )
            LOGGER.warning(
                "Outbox event %s will be retried (%s)",
                row.id,
                type(error).__name__,
            )
        else:
            row.published_at = datetime.now(UTC)
        return True


async def run_outbox(
    broker: RabbitBroker, session_factory: SessionFactory
) -> None:
    while True:
        try:
            if await publish_pending(broker, session_factory):
                continue
        except Exception as error:
            LOGGER.warning(
                "Outbox transaction failed (%s)", type(error).__name__
            )
        await asyncio.sleep(0.5)
