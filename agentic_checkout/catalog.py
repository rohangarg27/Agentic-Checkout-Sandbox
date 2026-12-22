"""Mock merchant catalog."""
import re

from agentic_checkout.models import Product

CATALOG: tuple[Product, ...] = (
    Product("KB-001", "Compact mechanical keyboard", "keyhaus", 7900),
    Product("KB-002", "Wireless ergonomic keyboard", "keyhaus", 14900),
    Product("MS-001", "Wireless mouse", "techmart", 2900),
    Product("MS-002", "Ergonomic vertical mouse", "techmart", 5900),
    Product("MN-001", "27-inch monitor", "techmart", 24900),
    Product("MN-002", "34-inch ultrawide monitor", "techmart", 44900),
    Product("HP-001", "Budget headphones", "shadydeals", 1900),
    Product("HP-002", "Studio headphones", "audiopro", 8900),
    Product("HP-003", "Noise-cancelling headphones", "audiopro", 29900),
    Product("SP-001", "Bookshelf speakers", "audiopro", 17900),
    Product("LT-001", "14-inch laptop", "techmart", 129900),
)


def _words(text: str) -> set[str]:
    # Dropping a trailing "s" lets "monitors" match "monitor".
    return {w.removesuffix("s") for w in re.findall(r"[a-z0-9]+", text.lower())}


def search(query: str, max_price_minor: int | None = None,
           catalog: tuple[Product, ...] = CATALOG) -> list[Product]:
    """Products whose name contains every query word, cheapest first."""
    wanted = _words(query)
    if not wanted:
        return []
    matches = [
        p for p in catalog
        if wanted <= _words(p.name) and (max_price_minor is None or p.price_minor <= max_price_minor)
    ]
    return sorted(matches, key=lambda p: (p.price_minor, p.sku))
