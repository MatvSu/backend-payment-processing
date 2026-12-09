from dishka import Provider, Scope, provide

from src.application.interactors.payments.accept_payment_request import (
    AcceptPaymentRequest,
)
from src.application.interactors.payments.process_payment import ProcessPayment


class InteractorProvider(Provider):
    accept_payment_request = provide(AcceptPaymentRequest, scope=Scope.REQUEST)
    process_payment = provide(ProcessPayment, scope=Scope.REQUEST)
