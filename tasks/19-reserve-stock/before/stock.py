"""Reserve items for orders."""


class Stock:
    """`load()` returns the number of items that are left and `save(number)` stores it."""

    def __init__(self, load, save):
        self.load = load
        self.save = save

    def reserve(self):
        """Take one item. Return False if none is left."""
        left = self.load()
        if left < 1:
            return False
        self.save(left - 1)
        return True
