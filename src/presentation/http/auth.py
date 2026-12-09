from hmac import compare_digest
from typing import Annotated

from dishka.integrations.fastapi import FromDishka, inject
from fastapi import Security
from fastapi.security import APIKeyHeader

from src.application.exceptions import InvalidAPIKeyError
from src.config import Settings

api_key = APIKeyHeader(name="X-API-Key", auto_error=False)


@inject
async def require_api_key(
    settings: FromDishka[Settings],
    key: Annotated[str | None, Security(api_key)],
) -> None:
    if key is None or not compare_digest(
        key.encode(), settings.api_key.get_secret_value().encode()
    ):
        raise InvalidAPIKeyError
