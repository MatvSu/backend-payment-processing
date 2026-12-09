import logging
from http import HTTPStatus

from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.application.exceptions import ApplicationError
from src.presentation.http.response_map import ERROR_RESPONSES

LOGGER = logging.getLogger(__name__)


class ExceptionMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(
        self, scope: Scope, receive: Receive, send: Send
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def send_response(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, send_response)
            return
        except ApplicationError as error:
            if response_started:
                raise
            result = ERROR_RESPONSES.get(type(error))
            if result is not None:
                status_code, detail = result
                await JSONResponse(
                    status_code=status_code, content={"detail": detail}
                )(scope, receive, send)
                return
            LOGGER.exception("Unhandled application error")
        except Exception:
            if response_started:
                raise
            LOGGER.exception("Unexpected HTTP request failure")
        await JSONResponse(
            status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
            content={"detail": "Internal Server Error"},
        )(scope, receive, send)
