"""Rules for selling."""

ADULT = 18


def may_buy(product, born, today):
    """Return True if a person with this birthday may buy the product today."""
    if not product.get("adults_only", False):
        return True
    age = (today - born).days // 365
    return age >= ADULT
