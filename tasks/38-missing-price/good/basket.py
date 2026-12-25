"""Prices for the shopping basket."""

PRICES = {"tea": 300, "salt": 90}


def price(product):
    """Return the price in cents, or None if there is none at the moment."""
    return PRICES.get(product)


def basket(products):
    """Return the total and the products without a price."""
    prices = {product: price(product) for product in products}
    missing = [product for product, cents in prices.items() if cents is None]
    total = sum(prices[p] for p in products if prices[p] is not None)
    return total, missing
