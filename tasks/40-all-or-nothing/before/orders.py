"""Take products from the stock."""


class Store:
    """`stock` maps a product to the number of pieces."""

    def __init__(self, stock):
        self.stock = stock

    def take(self, product):
        """Take one piece, or raise LookupError if there is none."""
        if self.stock.get(product, 0) < 1:
            raise LookupError(product)
        self.stock[product] -= 1
