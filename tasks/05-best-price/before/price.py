"""Work out what a customer pays, in cents."""


def price(total, voucher=0):
    """Return the total after the voucher, never below zero."""
    return max(total - voucher, 0)
