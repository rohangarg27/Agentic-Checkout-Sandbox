"""The three agents: search, cart and payment."""
import hashlib
from typing import Callable

from agentic_checkout import catalog
from agentic_checkout.audit import AuditLog
from agentic_checkout.models import Cart, CheckoutResult, Intent, Product, Status
from agentic_checkout.payment_client import PaymentError, PayoutClient
from agentic_checkout.policy import Decision, Policy

Approver = Callable[[Product], bool]


def deny_all(_: Product) -> bool:
    return False


class SearchAgent:
    def __init__(self, audit: AuditLog, products: tuple[Product, ...] = catalog.CATALOG):
        self.audit, self.products = audit, products

    def run(self, intent: Intent) -> list[Product]:
        results = catalog.search(intent.query, intent.max_price_minor, self.products)
        self.audit.record("search", query=intent.query, max_price_minor=intent.max_price_minor,
                          results=[p.sku for p in results])
        return results


class CartAgent:
    def __init__(self, audit: AuditLog):
        self.audit = audit

    def run(self, results: list[Product]) -> Cart:
        cart = Cart(min(results, key=lambda p: p.price_minor, default=None))
        self.audit.record("cart", sku=cart.item.sku if cart.item else None, total_minor=cart.total_minor)
        return cart


def idempotency_key(item: Product) -> str:
    """Same item and amount, same key: a retried checkout replays the original payout."""
    raw = f"{item.merchant}|{item.sku}|{item.price_minor}|{item.currency}"
    return "checkout-" + hashlib.sha256(raw.encode()).hexdigest()


class PaymentAgent:
    def __init__(self, audit: AuditLog, client: PayoutClient, policy: Policy | None = None,
                 approver: Approver = deny_all):
        self.audit, self.client, self.approver = audit, client, approver
        self.policy = policy or Policy()

    def run(self, cart: Cart) -> CheckoutResult:
        result = self._checkout(cart)
        self.audit.record("result", status=result.status.value, reason=result.reason, payout_id=result.payout_id)
        return result

    def _checkout(self, cart: Cart) -> CheckoutResult:
        item = cart.item
        if item is None:
            return CheckoutResult(Status.NO_ITEMS, "no matching products", cart)

        verdict = self.policy.evaluate(item.merchant, cart.total_minor)
        self.audit.record("policy", merchant=item.merchant, amount_minor=cart.total_minor,
                          decision=verdict.decision.value, reason=verdict.reason)
        if verdict.decision is Decision.NEEDS_APPROVAL:
            approved = self.approver(item) is True
            self.audit.record("approval", sku=item.sku, amount_minor=cart.total_minor, approved=approved)
            if not approved:
                return CheckoutResult(Status.REJECTED_BY_HUMAN, "approval not given", cart)
        elif verdict.decision is not Decision.ALLOW:
            return CheckoutResult(Status.BLOCKED, verdict.reason, cart)
        return self._pay(cart, item)

    def _pay(self, cart: Cart, item: Product) -> CheckoutResult:
        key = idempotency_key(item)
        # Logged before the call so a crash mid-payment still leaves a trace.
        self.audit.record("payment_requested", merchant=item.merchant, amount_minor=cart.total_minor,
                          idempotency_key=key)
        try:
            payout = self.client.create_payout(item.merchant, cart.total_minor, item.currency, key)
        except PaymentError as e:
            self.audit.record("payment_error", idempotency_key=key, error=str(e))
            return CheckoutResult(Status.PAYMENT_FAILED, str(e), cart)
        self.audit.record("payment", payout_id=payout.id, state=payout.state, replayed=payout.replayed)
        # The service answers 201 even when a payout was rolled back, so the state decides.
        if payout.state != "SETTLED":
            detail = f" ({payout.failure_reason})" if payout.failure_reason else ""
            return CheckoutResult(Status.PAYMENT_FAILED, f"payout is {payout.state}{detail}", cart,
                                  payout.id, payout.replayed)
        reason = "already paid earlier, no new charge" if payout.replayed else "payout settled"
        return CheckoutResult(Status.PAID, reason, cart, payout.id, payout.replayed)
