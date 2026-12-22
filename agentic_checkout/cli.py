"""Command-line entry point: python -m agentic_checkout.cli "buy a mouse"."""
import argparse
import sys

from agentic_checkout.audit import AuditLog
from agentic_checkout.models import Product, Status, format_money
from agentic_checkout.orchestrator import Orchestrator
from agentic_checkout.payment_client import PayoutClient
from agentic_checkout.planner import LLMPlanner, PlannerError, RuleBasedPlanner


def ask_human(item: Product) -> bool:
    try:
        answer = input(f"Approve {format_money(item.price_minor)} to {item.merchant} for {item.name}? [y/N] ")
    except EOFError:  # not interactive, so nobody approved
        return False
    return answer.strip().lower() in ("y", "yes")


def main(argv: list[str] | None = None) -> int:
    """Exit codes: 0 paid, 1 not paid, 2 request not understood."""
    parser = argparse.ArgumentParser(prog="agentic_checkout", description="Shop with agents that cannot overspend.")
    parser.add_argument("request", help='for example "buy a keyboard under $90"')
    parser.add_argument("--llm", action="store_true", help="use the LLM planner (model set by LLM_MODEL)")
    parser.add_argument("--payout-url", default="http://localhost:8000", help="payout service base URL")
    parser.add_argument("--audit-log", default="audit.jsonl", help="audit log path")
    args = parser.parse_args(argv)

    client = PayoutClient(args.payout_url)
    planner = LLMPlanner() if args.llm else RuleBasedPlanner()
    try:
        result = Orchestrator(client, AuditLog(args.audit_log), planner, approver=ask_human).checkout(args.request)
    except PlannerError as e:
        print(e, file=sys.stderr)
        return 2
    finally:
        client.close()

    if item := result.cart.item:
        print(f"Cart: {item.name} from {item.merchant}, {format_money(item.price_minor)}")
    print(f"{result.status.value}: {result.reason}")
    if result.payout_id:
        print(f"Payout: {result.payout_id}")
    return 0 if result.status is Status.PAID else 1


if __name__ == "__main__":
    sys.exit(main())
