"""Work out invoices. All amounts are whole cents."""


def total(lines):
    """Return the sum of (quantity, price) lines."""
    return sum(quantity * price for quantity, price in lines)
