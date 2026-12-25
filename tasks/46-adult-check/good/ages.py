"""Rules for selling."""

ADULT = 18


def may_buy(product, born, today):
    """Return True if a person with this birthday may buy the product today."""
    if not product.get("adults_only", False):
        return True
    had_birthday = (today.month, today.day) >= (born.month, born.day)
    age = today.year - born.year - (not had_birthday)
    return age >= ADULT
