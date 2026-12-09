import asyncio
import logging
from contextlib import suppress
from typing import Literal
from uuid import UUID

from dishka import make_async_container
from dishka_faststream import FromDishka, setup_dishka
from faststream import AckPolicy, FastStream
from faststream.rabbit import Channel, RabbitBroker, RabbitMessage
from pydantic import BaseModel

from src.application.dto.payments import PaymentByIdDTO
from src.application.interactors.payments.process_payment import ProcessPayment
from src.config import Settings
from src.infrastructure.database.session_factory import SessionFactory
from src.infrastructure.dependency_container.client_provider import (
    ClientProvider,
)
from src.infrastructure.dependency_container.config_provider import (
    ConfigProvider,
)
from src.infrastructure.dependency_container.database_provider import (
    DatabaseProvider,
)
from src.infrastructure.dependency_container.interactor_provider import (
    InteractorProvider,
)
from src.infrastructure.messaging.outbox_worker import run_outbox
from src.infrastructure.messaging.rabbit import (
    DEAD_KEY,
    DLX,
    EVENTS,
    MAX_ATTEMPTS,
    NEW_QUEUE,
    RETRY_ROUTES,
    declare_topology,
    publish_confirmed,
)

LOGGER = logging.getLogger(__name__)
RETRY_HEADER = "x-retry-count"


class PaymentNewMessage(BaseModel):
    event_type: Literal["payments.new"]
    payment_id: UUID


def create_app() -> FastStream:
    settings = Settings()
    broker = RabbitBroker(
        settings.rabbitmq_url,
        default_channel=Channel(
            prefetch_count=1, publisher_confirms=True, on_return_raises=True
        ),
    )
    app = FastStream(broker)
    container = make_async_container(
        ConfigProvider(settings),
        DatabaseProvider(),
        ClientProvider(),
        InteractorProvider(),
    )
    setup_dishka(
        container=container, app=app, finalize_container=True, auto_inject=True
    )
    outbox_task: asyncio.Task[None] | None = None

    @app.after_startup
    async def start_outbox() -> None:
        nonlocal outbox_task
        await declare_topology(broker)
        session_factory = await container.get(SessionFactory)
        outbox_task = asyncio.create_task(run_outbox(broker, session_factory))

    @app.on_shutdown
    async def stop_outbox() -> None:
        if outbox_task is not None:
            outbox_task.cancel()
            with suppress(asyncio.CancelledError):
                await outbox_task

    @broker.subscriber(
        NEW_QUEUE,
        EVENTS,
        ack_policy=AckPolicy.MANUAL,
        decoder=lambda message: message.body,
    )
    async def handle_payment(
        message: RabbitMessage, process_payment: FromDishka[ProcessPayment]
    ) -> None:
        try:
            event = PaymentNewMessage.model_validate_json(message.body)
            await process_payment(dto=PaymentByIdDTO(event.payment_id))
        except Exception as error:
            seen_retries = (message.headers or {}).get(RETRY_HEADER, 0)
            if not isinstance(seen_retries, int) or seen_retries < 0:
                seen_retries = MAX_ATTEMPTS - 1
            routing_key = (
                RETRY_ROUTES[seen_retries][0]
                if seen_retries < MAX_ATTEMPTS - 1
                else DEAD_KEY
            )
            LOGGER.warning(
                "Message %s moved to %s (%s)",
                message.message_id,
                routing_key,
                type(error).__name__,
            )
            try:
                await publish_confirmed(
                    broker,
                    message.body,
                    exchange=DLX,
                    routing_key=routing_key,
                    message_id=message.message_id,
                    correlation_id=message.correlation_id,
                    headers={
                        RETRY_HEADER: seen_retries + 1,
                        "x-last-error": type(error).__name__,
                    },
                )
            except Exception:
                LOGGER.warning(
                    "Failed to transfer message %s, "
                    "asking RabbitMQ to redeliver",
                    message.message_id,
                )
                await asyncio.sleep(1)
                await message.nack(requeue=True)
                return
        await message.ack()

    return app


if __name__ == "__main__":
    asyncio.run(create_app().run())
