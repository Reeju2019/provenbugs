"""Prices for the shopping basket."""

PRICES = {"tea": 300, "salt": 90}


def price(product):
    """Return the price in cents, or None if there is none at the moment."""
    return PRICES.get(product)
