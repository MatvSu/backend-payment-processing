import json
import subprocess
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from time import monotonic, sleep
from typing import Any, TypedDict, cast
from uuid import UUID, uuid4

import httpx
import pytest

PROJECT = "payment-processing-test"
API_PATH = "/api/v1/payments"


class WebhookAttempt(TypedDict):
    payload: dict[str, object]
    idempotency_key: str
    response_code: int
    time: float


def docker(*args: str) -> str:
    return subprocess.run(
        ["docker", *args],
        check=True,
        capture_output=True,
        encoding="utf-8",
        timeout=30,
    ).stdout.strip()


def wait_for[T](
    read: Callable[[], T], matches: Callable[[T], bool], timeout: float = 45
) -> T:
    deadline = monotonic() + timeout
    while True:
        value = read()
        if matches(value):
            return value
        if monotonic() >= deadline:
            pytest.fail(
                f"Condition not reached within {timeout} seconds. "
                f"Last result: {value!r}"
            )
        sleep(0.3)


@dataclass(frozen=True)
class PaymentState:
    status: str
    webhook_delivered: bool
    outbox_rows: int
    outbox_published: int
    publish_failures: int


@dataclass
class PaymentTestStack:
    api: httpx.Client
    broker_api: httpx.Client
    postgres_id: str
    postgres_user: str
    postgres_db: str
    rabbitmq_id: str
    receiver_id: str
    receiver_name: str

    def submit(
        self,
        key: str | None,
        *,
        amount: str = "125.50",
        receiver_path: str = "/ok",
    ) -> httpx.Response:
        headers = {"Idempotency-Key": key} if key is not None else {}
        return self.api.post(
            API_PATH,
            headers=headers,
            json={
                "amount": amount,
                "currency": "RUB",
                "description": "Integration test",
                "metadata": {"reference": "test"},
                "webhook_url": f"http://{self.receiver_name}:8081{receiver_path}",
            },
        )

    def state(self, payment_id: str) -> PaymentState:
        result = docker(
            "exec",
            self.postgres_id,
            "psql",
            "-U",
            self.postgres_user,
            "-d",
            self.postgres_db,
            "-Atc",
            f"""
            SELECT p.status, p.webhook_delivered_at IS NOT NULL,
                   count(o.id), count(o.published_at),
                   coalesce(max(o.attempts), 0)
            FROM payments p
            LEFT JOIN outbox o ON o.payload->>'payment_id' = p.id::text
            WHERE p.id = '{UUID(payment_id)}'
            GROUP BY p.id
        """,
        )
        status, delivered, count, published, failures = result.split("|")
        return PaymentState(
            status, delivered == "t", int(count), int(published), int(failures)
        )

    def await_delivery(self, payment_id: str) -> PaymentState:
        return wait_for(
            lambda: self.state(payment_id),
            lambda state: state.webhook_delivered,
        )

    def webhook_attempts(self, payment_id: str) -> list[WebhookAttempt]:
        return [
            event
            for line in docker("logs", self.receiver_id).splitlines()
            if (event := cast(WebhookAttempt, json.loads(line)))["payload"][
                "payment_id"
            ]
            == payment_id
        ]

    def dead_letter_count(self) -> int | None:
        response = self.broker_api.get("/api/queues/%2F/payments.new.dlq")
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return int(response.json().get("messages", 0))


def running_service(service: str) -> dict[str, Any]:
    container_ids = docker(
        "ps",
        "-q",
        "--filter",
        f"label=com.docker.compose.project={PROJECT}",
        "--filter",
        f"label=com.docker.compose.service={service}",
    ).splitlines()
    if len(container_ids) != 1:
        pytest.fail(
            f"Expected one running {service} in {PROJECT}. "
            "See README for the test stack command."
        )
    return cast(
        dict[str, Any], json.loads(docker("inspect", container_ids[0]))[0]
    )


def consumer_process() -> tuple[str, str, int]:
    consumer = running_service("consumer")
    return (
        consumer["Id"],
        consumer["State"]["StartedAt"],
        consumer["RestartCount"],
    )


def loopback_url(container: dict[str, Any], port: int) -> str:
    bindings = container["NetworkSettings"]["Ports"].get(f"{port}/tcp") or []
    for binding in bindings:
        if binding["HostIp"] == "127.0.0.1":
            return f"http://127.0.0.1:{binding['HostPort']}"
    pytest.fail(f"Test container needs a loopback mapping for {port}/tcp")


def container_env(container: dict[str, Any]) -> dict[str, str]:
    return dict(entry.split("=", 1) for entry in container["Config"]["Env"])


@pytest.fixture(scope="session")
def stack() -> Iterator[PaymentTestStack]:
    api = running_service("api")
    rabbitmq = running_service("rabbitmq")
    postgres = running_service("postgres")
    api_key = container_env(api)["API_KEY"]
    broker_env = container_env(rabbitmq)
    postgres_env = container_env(postgres)
    receiver_name = f"{PROJECT}-webhook-{uuid4().hex[:8]}"
    receiver = docker(
        "create",
        "--name",
        receiver_name,
        "--network",
        f"{PROJECT}_default",
        "--entrypoint",
        "python",
        api["Image"],
        "-u",
        "/tmp/webhook_receiver.py",
    )
    try:
        docker(
            "cp",
            str(Path(__file__).with_name("webhook_receiver.py")),
            f"{receiver}:/tmp/webhook_receiver.py",
        )
        docker("start", receiver)
        with (
            httpx.Client(
                base_url=loopback_url(api, 8000),
                headers={"X-API-Key": api_key},
                trust_env=False,
            ) as client,
            httpx.Client(
                base_url=loopback_url(rabbitmq, 15672),
                auth=(
                    broker_env["RABBITMQ_DEFAULT_USER"],
                    broker_env["RABBITMQ_DEFAULT_PASS"],
                ),
                trust_env=False,
            ) as broker_api,
        ):
            test_stack = PaymentTestStack(
                api=client,
                broker_api=broker_api,
                postgres_id=postgres["Id"],
                postgres_user=postgres_env["POSTGRES_USER"],
                postgres_db=postgres_env["POSTGRES_DB"],
                rabbitmq_id=rabbitmq["Id"],
                receiver_id=receiver,
                receiver_name=receiver_name,
            )
            wait_for(
                test_stack.dead_letter_count, lambda count: count is not None
            )
            yield test_stack
    finally:
        docker("rm", "--force", receiver)


def test_post_replays_one_payment_and_outbox_event(
    stack: PaymentTestStack,
) -> None:
    key = str(uuid4())
    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(stack.submit, [key] * 8))

    assert [response.status_code for response in responses] == [202] * 8
    payment_id = responses[0].json()["payment_id"]
    assert {response.json()["payment_id"] for response in responses} == {
        payment_id
    }
    state = stack.await_delivery(payment_id)
    assert state.outbox_rows == state.outbox_published == 1
    assert len(stack.webhook_attempts(payment_id)) == 1


def test_post_conflicts_when_request_changes_for_same_key(
    stack: PaymentTestStack,
) -> None:
    key = str(uuid4())
    first = stack.submit(key)
    assert first.status_code == 202
    second = stack.submit(key, amount="125.51")
    assert second.status_code == 409

    payment_id = first.json()["payment_id"]
    detail = stack.api.get(f"{API_PATH}/{payment_id}")
    assert detail.status_code == 200
    assert Decimal(detail.json()["amount"]) == Decimal("125.50")
    assert stack.await_delivery(payment_id).outbox_rows == 1


def test_post_requires_idempotency_key(stack: PaymentTestStack) -> None:
    response = stack.submit(None)

    assert response.status_code == 422
    assert any(
        error["loc"] == ["header", "Idempotency-Key"]
        and error["type"] == "missing"
        for error in response.json()["detail"]
    )


def test_outbox_publishes_after_broker_recovers(
    stack: PaymentTestStack,
) -> None:
    process = consumer_process()
    docker("stop", stack.rabbitmq_id)
    try:
        response = stack.submit(str(uuid4()))
        assert response.status_code == 202
        payment_id = response.json()["payment_id"]
        pending = wait_for(
            lambda: stack.state(payment_id),
            lambda state: state.publish_failures > 0,
        )
        assert pending.status == "pending"
        assert pending.outbox_rows == 1 and pending.outbox_published == 0
        assert consumer_process() == process
    finally:
        docker("start", stack.rabbitmq_id)

    recovered = stack.await_delivery(payment_id)
    assert recovered.status in {"succeeded", "failed"}
    assert recovered.outbox_rows == recovered.outbox_published == 1
    assert consumer_process() == process


def test_webhook_retries_with_same_payment_result(
    stack: PaymentTestStack,
) -> None:
    response = stack.submit(str(uuid4()), receiver_path="/flaky")
    assert response.status_code == 202
    payment_id = response.json()["payment_id"]
    stack.await_delivery(payment_id)

    first, second = stack.webhook_attempts(payment_id)
    assert (first["response_code"], second["response_code"]) == (503, 204)
    assert first["payload"] == second["payload"]
    assert first["idempotency_key"] == second["idempotency_key"] == payment_id
    assert second["time"] - first["time"] >= 0.9


def test_webhook_dead_letters_after_three_failures(
    stack: PaymentTestStack,
) -> None:
    initial = stack.dead_letter_count()
    assert initial is not None
    response = stack.submit(str(uuid4()), receiver_path="/fail")
    assert response.status_code == 202
    payment_id = response.json()["payment_id"]

    wait_for(stack.dead_letter_count, lambda count: count == initial + 1)
    attempts = stack.webhook_attempts(payment_id)
    assert [attempt["response_code"] for attempt in attempts] == [503, 503, 503]
    assert attempts[1]["time"] - attempts[0]["time"] >= 0.9
    assert attempts[2]["time"] - attempts[1]["time"] >= 1.9
    assert (
        attempts[0]["payload"]
        == attempts[1]["payload"]
        == attempts[2]["payload"]
    )
    assert not stack.state(payment_id).webhook_delivered


def test_payment_endpoints_require_api_key_and_return_details(
    stack: PaymentTestStack,
) -> None:
    with httpx.Client(
        base_url=stack.api.base_url, trust_env=False
    ) as anonymous:
        assert anonymous.post(API_PATH, json={}).status_code == 401
        assert anonymous.get(f"{API_PATH}/{uuid4()}").status_code == 401
    assert stack.api.get(f"{API_PATH}/{uuid4()}").status_code == 404

    response = stack.submit(str(uuid4()))
    assert response.status_code == 202
    payment_id = response.json()["payment_id"]
    stack.await_delivery(payment_id)
    detail = stack.api.get(f"{API_PATH}/{payment_id}")
    assert detail.status_code == 200
    payment = detail.json()
    assert payment["payment_id"] == payment_id
    assert payment["status"] in {"succeeded", "failed"}
    assert payment["processed_at"]
    assert payment["currency"] == "RUB" and payment["metadata"] == {
        "reference": "test"
    }
