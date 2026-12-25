"""Work out invoices. All amounts are whole cents."""


def total(lines):
    """Return the sum of (quantity, price) lines with tax."""
    nets = [quantity * price for quantity, price in lines]
    return sum(net + _tax(net) for net in nets)


def _tax(net):
    return (net * 19 + 50) // 100
