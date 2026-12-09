import asyncio
from typing import Any

from faststream.rabbit import (
    ExchangeType,
    QueueType,
    RabbitBroker,
    RabbitExchange,
    RabbitQueue,
)
from faststream.rabbit.schemas.queue import QuorumQueueArgs

EVENTS = RabbitExchange(
    "payments.events", type=ExchangeType.TOPIC, durable=True
)
DLX = RabbitExchange("payments.dlx", type=ExchangeType.TOPIC, durable=True)
DEAD_KEY = "payments.new.dead"
REDELIVER_KEY = "payments.new.redeliver"
RETRY_ROUTES = (
    ("payments.new.retry.1s", 1000),
    ("payments.new.retry.2s", 2000),
)
MAX_ATTEMPTS = len(RETRY_ROUTES) + 1


def dead_letter_arguments(routing_key: str) -> QuorumQueueArgs:
    return {
        "x-dead-letter-exchange": DLX.name,
        "x-dead-letter-routing-key": routing_key,
        "x-dead-letter-strategy": "at-least-once",
        "x-overflow": "reject-publish",
    }


NEW_QUEUE = RabbitQueue(
    "payments.new",
    queue_type=QueueType.QUORUM,
    durable=True,
    arguments=dead_letter_arguments(DEAD_KEY),
)


async def declare_topology(broker: RabbitBroker) -> None:
    events = await broker.declare_exchange(EVENTS)
    dlx = await broker.declare_exchange(DLX)
    dead = await broker.declare_queue(
        RabbitQueue(
            "payments.new.dlq", queue_type=QueueType.QUORUM, durable=True
        )
    )
    await dead.bind(dlx, routing_key=DEAD_KEY)
    queue = await broker.declare_queue(NEW_QUEUE)
    await queue.bind(events, routing_key=NEW_QUEUE.name)
    await queue.bind(dlx, routing_key=REDELIVER_KEY)

    for routing_key, delay_ms in RETRY_ROUTES:
        retry = await broker.declare_queue(
            RabbitQueue(
                routing_key,
                queue_type=QueueType.QUORUM,
                durable=True,
                arguments={
                    **dead_letter_arguments(REDELIVER_KEY),
                    "x-message-ttl": delay_ms,
                },
            )
        )
        await retry.bind(dlx, routing_key=routing_key)


async def publish_confirmed(
    broker: RabbitBroker,
    body: bytes | dict[str, str],
    *,
    exchange: RabbitExchange,
    routing_key: str,
    message_id: str | None,
    correlation_id: str | None,
    headers: dict[str, Any] | None = None,
) -> None:
    async with asyncio.timeout(5):
        confirmation = await broker.publish(
            body,
            exchange=exchange,
            routing_key=routing_key,
            message_id=message_id,
            correlation_id=correlation_id,
            headers=headers,
            persist=True,
            mandatory=True,
        )
    if confirmation is None:
        raise RuntimeError("RabbitMQ did not confirm publication")
