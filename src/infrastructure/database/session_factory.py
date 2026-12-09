from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


class SessionFactory:
    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = factory

    def __call__(self) -> AsyncSession:
        return self._factory()
