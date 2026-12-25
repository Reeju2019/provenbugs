"""Take products from the stock."""

from collections import Counter


class Store:
    """`stock` maps a product to the number of pieces."""

    def __init__(self, stock):
        self.stock = stock

    def take(self, product):
        """Take one piece, or raise LookupError if there is none."""
        if self.stock.get(product, 0) < 1:
            raise LookupError(product)
        self.stock[product] -= 1

    def order(self, products):
        """Take one piece of each product in the list, or nothing at all."""
        for product, count in Counter(products).items():
            if self.stock.get(product, 0) < count:
                raise LookupError(product)
        for product in products:
            self.take(product)
