import pytest

from agentic_checkout.policy import Decision, Policy


@pytest.mark.parametrize("amount, expected", [
    (1, Decision.ALLOW),
    (10_000, Decision.ALLOW),
    (10_001, Decision.NEEDS_APPROVAL),
    (50_000, Decision.NEEDS_APPROVAL),
    (50_001, Decision.DENY),
    (0, Decision.DENY),
    (-100, Decision.DENY),
    (99.5, Decision.DENY),
])
def test_amount_boundaries(amount, expected):
    assert Policy().evaluate("techmart", amount).decision is expected


@pytest.mark.parametrize("merchant", ["shadydeals", "", "TechMart", "techmart "])
def test_unlisted_merchant_is_denied(merchant):
    result = Policy().evaluate(merchant, 100)
    assert result.decision is Decision.DENY
    assert "merchant not allowed" in result.reason


def test_policy_is_configurable():
    policy = Policy(spend_limit_minor=300, approval_threshold_minor=200, allowed_merchants=frozenset({"acme"}))
    assert policy.evaluate("acme", 200).decision is Decision.ALLOW
    assert policy.evaluate("acme", 201).decision is Decision.NEEDS_APPROVAL
    assert policy.evaluate("acme", 301).decision is Decision.DENY
    assert policy.evaluate("techmart", 100).decision is Decision.DENY
