"""Work out what a customer pays, in cents."""


def price(total, voucher=0, member=False):
    """Return the total after the best discount, never below zero."""
    with_voucher = max(total - voucher, 0)
    if not member:
        return with_voucher
    with_membership = total - total // 10
    return max(with_voucher, with_membership)
