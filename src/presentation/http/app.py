from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from dishka import make_async_container
from dishka.integrations.fastapi import setup_dishka
from fastapi import FastAPI

from src.config import Settings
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
from src.presentation.http.middlewares import ExceptionMiddleware
from src.presentation.http.routes.payments import router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    try:
        yield
    finally:
        await app.state.dishka_container.close()


def create_app() -> FastAPI:
    container = make_async_container(
        ConfigProvider(Settings()),
        DatabaseProvider(),
        ClientProvider(),
        InteractorProvider(),
    )
    app = FastAPI(
        title="Payment Processing",
        redoc_url=None,
        redirect_slashes=False,
        lifespan=lifespan,
    )
    app.include_router(router)
    setup_dishka(container=container, app=app)
    app.add_middleware(ExceptionMiddleware)
    return app
