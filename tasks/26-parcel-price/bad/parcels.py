"""Work out the price of a parcel in euros."""

from bisect import bisect_right

LIMITS = [2, 5, 10]
PRICES = [4, 6, 9]


def price(weight):
    """Return the price for the first limit that the weight fits into."""
    if weight > LIMITS[-1]:
        raise ValueError("too heavy")
    return PRICES[min(bisect_right(LIMITS, weight), 2)]
