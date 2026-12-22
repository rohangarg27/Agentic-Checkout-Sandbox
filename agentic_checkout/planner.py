"""Planners turn a request into an Intent. They cannot authorise payments."""
import json
import os
import re
from decimal import Decimal, InvalidOperation
from typing import Callable, Protocol

from agentic_checkout.models import Intent

DEFAULT_MODEL = "gemini/gemini-flash-latest"


class PlannerError(Exception):
    """The request could not be turned into a valid Intent."""


class Planner(Protocol):
    def plan(self, request: str) -> Intent: ...


def _to_minor(amount: str) -> int:
    value = Decimal(amount)
    if not value.is_finite():
        raise ValueError("price must be finite")
    return int(value * 100)


_AMOUNT = r"(?P<{0}>\d[\d,]*(?:\.\d+)?)(?![\d-])"
_BUDGET = re.compile(
    r"(?:\b(?:under|below|less than|up to|at most|no more than|within|max(?:imum)?(?: of)?|budget of)\s*\$?\s*"
    + _AMOUNT.format("worded")
    + r"|(?:\bfor\s+)?\$\s*" + _AMOUNT.format("symbol")
    + r")(?:\s*(?:dollars|usd|bucks)\b)?",
    re.IGNORECASE,
)
_FILLER = frozenset(
    "a an the i me my we us you to of for with and or some new please can could would like want need "
    "buy get find order purchase search looking look shop show cheap cheapest one".split()
)


class RuleBasedPlanner:
    """Offline planner: a price phrase becomes the budget, the remaining words the query."""

    def plan(self, request: str) -> Intent:
        budgets = [_to_minor((m["worded"] or m["symbol"]).replace(",", "")) for m in _BUDGET.finditer(request)]
        words = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", _BUDGET.sub(" ", request).lower())
        query = " ".join(w for w in words if w not in _FILLER)
        try:
            return Intent(query, min(budgets) if budgets else None)
        except ValueError as e:
            raise PlannerError(f"could not understand the request: {e}") from e


_SYSTEM_PROMPT = (
    "Extract a shopping intent from the user's message. Reply with only a JSON object: "
    '{"query": string, "max_price": number or null}. '
    '"query" is the product in as few words as possible, without verbs or prices. '
    '"max_price" is the budget in dollars, or null if none was given.'
)


class LLMPlanner:
    """Planner backed by any LiteLLM model. Its output is validated like untrusted input."""

    def __init__(self, model: str | None = None, completion: Callable | None = None):
        self.model = model or os.getenv("LLM_MODEL") or DEFAULT_MODEL
        self._completion = completion

    def plan(self, request: str) -> Intent:
        completion = self._completion
        if completion is None:
            from litellm import completion  # slow import, only needed for --llm
        try:
            resp = completion(
                model=self.model,
                messages=[{"role": "system", "content": _SYSTEM_PROMPT}, {"role": "user", "content": request}],
                response_format={"type": "json_object"},
            )
            content = resp.choices[0].message.content
        except Exception as e:  # providers raise many unrelated types
            summary = (str(e).splitlines() or [type(e).__name__])[0]  # LiteLLM embeds tracebacks
            raise PlannerError(f"LLM call failed: {summary}") from e
        return self._parse(content)

    @staticmethod
    def _parse(content: str) -> Intent:
        try:
            data = json.loads(content)
            price = data["max_price"]
            if price is not None and type(price) not in (int, float):
                raise ValueError("max_price must be a number or null")
            return Intent(data["query"], None if price is None else _to_minor(str(price)))
        except (ValueError, KeyError, TypeError, InvalidOperation) as e:
            raise PlannerError(f"LLM returned an invalid intent: {e}") from e
