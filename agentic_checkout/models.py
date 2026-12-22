"""Data types passed between the agents. All amounts are integers in minor units (cents)."""
from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True)
class Intent:
    """What the user wants. Carries no authority to pay."""

    query: str
    max_price_minor: int | None = None

    def __post_init__(self):
        if not isinstance(self.query, str) or not self.query.strip():
            raise ValueError("intent query must be a non-empty string")
        price = self.max_price_minor
        if price is not None and (type(price) is not int or price <= 0):
            raise ValueError("intent max price must be a positive integer in minor units")


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    merchant: str
    price_minor: int
    currency: str = "USD"


@dataclass(frozen=True)
class Cart:
    item: Product | None = None

    @property
    def total_minor(self) -> int:
        return self.item.price_minor if self.item else 0


class Status(str, Enum):
    PAID = "PAID"
    BLOCKED = "BLOCKED"
    REJECTED_BY_HUMAN = "REJECTED_BY_HUMAN"
    NO_ITEMS = "NO_ITEMS"
    PAYMENT_FAILED = "PAYMENT_FAILED"


@dataclass(frozen=True)
class CheckoutResult:
    status: Status
    reason: str
    cart: Cart
    payout_id: str | None = None
    replayed: bool = False


def format_money(minor: int) -> str:
    return f"${minor // 100:,}.{minor % 100:02d}"
