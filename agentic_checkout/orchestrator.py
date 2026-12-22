"""Wires planner -> search -> cart -> payment."""
from agentic_checkout.agents import Approver, CartAgent, PaymentAgent, SearchAgent, deny_all
from agentic_checkout.audit import AuditLog
from agentic_checkout.catalog import CATALOG
from agentic_checkout.models import CheckoutResult, Product
from agentic_checkout.payment_client import PayoutClient
from agentic_checkout.planner import Planner, PlannerError, RuleBasedPlanner
from agentic_checkout.policy import Policy


class Orchestrator:
    def __init__(self, client: PayoutClient, audit: AuditLog, planner: Planner | None = None,
                 policy: Policy | None = None, approver: Approver = deny_all,
                 products: tuple[Product, ...] = CATALOG):
        self.audit = audit
        self.planner = planner or RuleBasedPlanner()
        self.search = SearchAgent(audit, products)
        self.cart = CartAgent(audit)
        self.payment = PaymentAgent(audit, client, policy, approver)

    def checkout(self, request: str) -> CheckoutResult:
        self.audit.start_run()
        planner = type(self.planner).__name__
        try:
            intent = self.planner.plan(request)
        except PlannerError as e:
            self.audit.record("planner_error", planner=planner, request=request, error=str(e))
            raise
        self.audit.record("planner", planner=planner, request=request, query=intent.query,
                          max_price_minor=intent.max_price_minor)
        return self.payment.run(self.cart.run(self.search.run(intent)))
