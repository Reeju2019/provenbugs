"""Work out when a subscription is paid."""

from calendar import monthrange
from datetime import date


def first_payment(start: date) -> date:
    """The first payment is on the day the subscription starts."""
    return start


def payment(start, months):
    """Return the date `months` months later, or the last day of a short month."""
    years, month = divmod(start.month - 1 + months, 12)
    year = start.year + years
    day = min(start.day, monthrange(year, month + 1)[1])
    return date(year, month + 1, day)
