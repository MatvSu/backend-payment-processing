from collections.abc import AsyncIterable

from dishka import Provider, Scope, provide
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.application.interfaces.readers import PaymentReader
from src.application.interfaces.repositories import PaymentRepository
from src.application.interfaces.stores import OutboxStore
from src.config import Settings
from src.domain.payments.payment import Payment
from src.domain.uow import MapperRegistry, UnitOfWork
from src.infrastructure.database.mappers.payments import PaymentMapper
from src.infrastructure.database.readers.payments import SqlAlchemyPaymentReader
from src.infrastructure.database.repositories.payments import (
    SqlAlchemyPaymentRepository,
)
from src.infrastructure.database.session_factory import SessionFactory
from src.infrastructure.database.stores.outbox import SqlAlchemyOutboxStore


class DatabaseProvider(Provider):
    @provide(scope=Scope.APP)
    async def engine(self, settings: Settings) -> AsyncIterable[AsyncEngine]:
        engine = create_async_engine(settings.database_url, pool_pre_ping=True)
        try:
            yield engine
        finally:
            await engine.dispose()

    @provide(scope=Scope.APP)
    def session_factory(self, engine: AsyncEngine) -> SessionFactory:
        return SessionFactory(
            async_sessionmaker(engine, expire_on_commit=False)
        )

    @provide(scope=Scope.REQUEST)
    async def session(
        self, session_factory: SessionFactory
    ) -> AsyncIterable[AsyncSession]:
        async with session_factory() as session:
            yield session

    @provide(scope=Scope.REQUEST)
    async def uow(self, session: AsyncSession) -> AsyncIterable[UnitOfWork]:
        uow = UnitOfWork(
            session, MapperRegistry({Payment: PaymentMapper(session)})
        )
        try:
            yield uow
        finally:
            try:
                if session.in_transaction():
                    await uow.rollback()
            finally:
                uow.close()

    payments = provide(
        SqlAlchemyPaymentRepository,
        provides=PaymentRepository,
        scope=Scope.REQUEST,
    )
    reader = provide(
        SqlAlchemyPaymentReader, provides=PaymentReader, scope=Scope.REQUEST
    )
    outbox = provide(
        SqlAlchemyOutboxStore, provides=OutboxStore, scope=Scope.REQUEST
    )
