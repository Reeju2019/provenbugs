"""Work out when a subscription is paid."""

from datetime import date


def first_payment(start: date) -> date:
    """The first payment is on the day the subscription starts."""
    return start
