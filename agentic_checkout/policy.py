"""Deterministic policy engine. No LLM output can change what is decided here."""
from dataclasses import dataclass
from enum import Enum


class Decision(str, Enum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    NEEDS_APPROVAL = "NEEDS_APPROVAL"


@dataclass(frozen=True)
class PolicyResult:
    decision: Decision
    reason: str


@dataclass(frozen=True)
class Policy:
    spend_limit_minor: int = 50_000
    approval_threshold_minor: int = 10_000
    allowed_merchants: frozenset[str] = frozenset({"keyhaus", "techmart", "audiopro"})

    def evaluate(self, merchant: str, amount_minor: int) -> PolicyResult:
        if merchant not in self.allowed_merchants:
            return PolicyResult(Decision.DENY, f"merchant not allowed: {merchant}")
        if type(amount_minor) is not int or amount_minor <= 0:
            return PolicyResult(Decision.DENY, "amount must be a positive integer")
        if amount_minor > self.spend_limit_minor:
            return PolicyResult(Decision.DENY, "over spend limit")
        if amount_minor > self.approval_threshold_minor:
            return PolicyResult(Decision.NEEDS_APPROVAL, "above approval threshold")
        return PolicyResult(Decision.ALLOW, "within policy")
