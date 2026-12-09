class ApplicationError(Exception):
    pass


class PaymentNotFoundError(ApplicationError):
    pass


class PaymentIdempotencyConflictError(ApplicationError):
    pass


class InvalidAPIKeyError(ApplicationError):
    pass
