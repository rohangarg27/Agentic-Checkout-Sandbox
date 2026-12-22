import json

import httpx
import pytest

from agentic_checkout.audit import AuditLog
from agentic_checkout.orchestrator import Orchestrator
from agentic_checkout.payment_client import PayoutClient


class FakePayoutService:
    """Mimics the payout API: 201 for a new key, 200 with the original payout for a repeat."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.payouts: dict[str, dict] = {}
        self.state = "SETTLED"
        self.failures: list = []  # status codes or exceptions served before normal behaviour

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.failures:
            failure = self.failures.pop(0)
            if isinstance(failure, Exception):
                raise failure
            return httpx.Response(failure)
        key = request.headers["Idempotency-Key"]
        if key in self.payouts:
            return httpx.Response(200, json=self.payouts[key])
        payout = {"id": f"payout-{len(self.payouts) + 1}", "state": self.state, "failure_reason": None,
                  **json.loads(request.content)}
        self.payouts[key] = payout
        return httpx.Response(201, json=payout)


@pytest.fixture
def service():
    return FakePayoutService()


@pytest.fixture
def client(service):
    return PayoutClient(transport=httpx.MockTransport(service), sleep=lambda _: None)


@pytest.fixture
def audit(tmp_path):
    return AuditLog(tmp_path / "audit.jsonl")


@pytest.fixture
def events(audit):
    return lambda: [json.loads(line) for line in audit.path.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def make(client, audit):
    return lambda **kwargs: Orchestrator(client, audit, **kwargs)
