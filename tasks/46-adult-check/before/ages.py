"""Rules for selling."""

ADULT = 18


def may_buy(product):
    """Return True if anyone may buy the product."""
    return not product.get("adults_only", False)
