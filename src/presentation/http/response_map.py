from http import HTTPStatus

from src.application.exceptions import (
    ApplicationError,
    InvalidAPIKeyError,
    PaymentIdempotencyConflictError,
    PaymentNotFoundError,
)

ERROR_RESPONSES: dict[type[ApplicationError], tuple[HTTPStatus, str]] = {
    InvalidAPIKeyError: (HTTPStatus.UNAUTHORIZED, "Invalid or missing API key"),
    PaymentNotFoundError: (HTTPStatus.NOT_FOUND, "Payment not found"),
    PaymentIdempotencyConflictError: (
        HTTPStatus.CONFLICT,
        "Idempotency-Key is already used for another request",
    ),
}
