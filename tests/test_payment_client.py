import httpx
import pytest

from agentic_checkout.payment_client import PaymentError, PayoutClient


def pay(client):
    return client.create_payout("techmart", 2900, "USD", "key-1")


@pytest.mark.parametrize("failure", [503, 409, httpx.ReadTimeout("timed out"), httpx.ConnectError("refused")])
def test_transient_failure_is_retried_with_the_same_key(client, service, failure):
    service.failures = [failure]
    assert pay(client).state == "SETTLED"
    assert [r.headers["Idempotency-Key"] for r in service.requests] == ["key-1", "key-1"]


def test_gives_up_after_max_attempts(client, service):
    service.failures = [500] * 10
    with pytest.raises(PaymentError, match="500"):
        pay(client)
    assert len(service.requests) == 3


def test_client_error_is_not_retried(client, service):
    service.failures = [422]
    with pytest.raises(PaymentError, match="422"):
        pay(client)
    assert len(service.requests) == 1


@pytest.mark.parametrize("response", [
    httpx.Response(200, text="<html>"), httpx.Response(200, json={}), httpx.Response(200, json=[]),
])
def test_malformed_response(response):
    client = PayoutClient(transport=httpx.MockTransport(lambda _: response))
    with pytest.raises(PaymentError, match="unexpected"):
        pay(client)
