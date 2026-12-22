import json

import pytest

from agentic_checkout.models import Status
from agentic_checkout.planner import PlannerError


def approve(_):
    return True


def never_asked(_):
    pytest.fail("approver should not be asked")


def test_small_purchase_is_paid(make, service):
    result = make(approver=never_asked).checkout("buy a mouse")
    assert result.status is Status.PAID
    assert result.payout_id == "payout-1"
    assert len(service.requests) == 1
    assert json.loads(service.requests[0].content) == {
        "recipient": "techmart", "amount_minor": 2900, "currency": "USD"}


def test_over_limit_is_blocked_even_with_a_willing_approver(make, service):
    result = make(approver=never_asked).checkout("buy a laptop")
    assert (result.status, result.reason) == (Status.BLOCKED, "over spend limit")
    assert service.requests == []


def test_unlisted_merchant_is_blocked(make, service):
    result = make(approver=never_asked).checkout("buy budget headphones")
    assert result.status is Status.BLOCKED
    assert "shadydeals" in result.reason
    assert service.requests == []


def test_human_rejection_blocks_payment(make, service):
    result = make(approver=lambda _: False).checkout("buy a monitor")
    assert result.status is Status.REJECTED_BY_HUMAN
    assert service.requests == []


def test_default_approver_denies(make, service):
    assert make().checkout("buy a monitor").status is Status.REJECTED_BY_HUMAN
    assert service.requests == []


def test_only_true_counts_as_approval(make, service):
    assert make(approver=lambda _: "no").checkout("buy a monitor").status is Status.REJECTED_BY_HUMAN
    assert service.requests == []


def test_human_approval_allows_payment(make, service):
    result = make(approver=approve).checkout("buy a monitor")
    assert result.status is Status.PAID
    assert json.loads(service.requests[0].content)["amount_minor"] == 24900


@pytest.mark.parametrize("request_text", ["buy a toaster", "buy a keyboard under $10"])
def test_no_results(make, service, request_text):
    assert make().checkout(request_text).status is Status.NO_ITEMS
    assert service.requests == []


def test_cheapest_match_within_budget(make):
    assert make().checkout("buy a keyboard under $90").cart.item.sku == "KB-001"


def test_repeated_checkout_does_not_pay_twice(make, service):
    first, second = make().checkout("buy a mouse"), make().checkout("buy a mouse")
    assert first.payout_id == second.payout_id
    assert (first.replayed, second.replayed) == (False, True)
    assert len(service.payouts) == 1


def test_different_items_use_different_keys(make, service):
    make().checkout("buy a mouse")
    make().checkout("buy a keyboard")
    assert len(service.payouts) == 2


def test_rolled_back_payout_is_not_reported_as_paid(make, service):
    service.state = "ROLLED_BACK"
    result = make().checkout("buy a mouse")
    assert result.status is Status.PAYMENT_FAILED
    assert "ROLLED_BACK" in result.reason


def test_service_outage(make, service, events):
    service.failures = [500] * 3
    assert make().checkout("buy a mouse").status is Status.PAYMENT_FAILED
    assert [e["event"] for e in events()][-3:] == ["payment_requested", "payment_error", "result"]


@pytest.mark.parametrize("request_text, expected", [
    ("buy a mouse", ["planner", "search", "cart", "policy", "payment_requested", "payment", "result"]),
    ("buy a monitor", ["planner", "search", "cart", "policy", "approval", "payment_requested", "payment", "result"]),
    ("buy a laptop", ["planner", "search", "cart", "policy", "result"]),
    ("buy a toaster", ["planner", "search", "cart", "result"]),
])
def test_audit_is_complete(make, events, request_text, expected):
    make(approver=approve).checkout(request_text)
    assert [e["event"] for e in events()] == expected
    assert len({e["run_id"] for e in events()}) == 1


def test_audit_is_append_only_across_runs(make, audit, events):
    make().checkout("buy a mouse")
    before = audit.path.read_text(encoding="utf-8")
    make().checkout("buy a laptop")
    assert audit.path.read_text(encoding="utf-8").startswith(before)
    assert len({e["run_id"] for e in events()}) == 2


def test_planner_failure_is_audited(make, service, events):
    with pytest.raises(PlannerError):
        make().checkout("buy a")
    assert [e["event"] for e in events()] == ["planner_error"]
    assert service.requests == []
