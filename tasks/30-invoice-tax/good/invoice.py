"""Work out invoices. All amounts are whole cents."""


def total(lines):
    """Return the sum of (quantity, price) lines with tax."""
    net = sum(quantity * price for quantity, price in lines)
    return net + _tax(net)


def _tax(net):
    return (net * 19 + 50) // 100
