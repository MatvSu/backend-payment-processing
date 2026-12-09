import json
from collections import Counter
from http.server import BaseHTTPRequestHandler, HTTPServer
from time import monotonic


class WebhookReceiver(BaseHTTPRequestHandler):
    attempts: Counter[tuple[str, str]] = Counter()

    def do_GET(self) -> None:
        self.send_response(204)
        self.end_headers()

    def do_POST(self) -> None:
        payload = json.loads(
            self.rfile.read(int(self.headers["Content-Length"]))
        )
        key = (self.path, payload["payment_id"])
        self.attempts[key] += 1
        first_flaky_attempt = self.path == "/flaky" and self.attempts[key] == 1
        status = 503 if self.path == "/fail" or first_flaky_attempt else 204
        print(
            json.dumps(
                {
                    "payload": payload,
                    "response_code": status,
                    "time": monotonic(),
                    "idempotency_key": self.headers.get("Idempotency-Key"),
                }
            ),
            flush=True,
        )
        self.send_response(status)
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        pass


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8081), WebhookReceiver).serve_forever()
