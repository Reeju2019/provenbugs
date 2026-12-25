"""Reserve items for orders."""


class Stock:
    """The number of items that are left."""

    def __init__(self, left):
        self.left = left

    def reserve(self):
        """Take one item. Return False if none is left."""
        if self.left < 1:
            return False
        self.left -= 1
        return True
