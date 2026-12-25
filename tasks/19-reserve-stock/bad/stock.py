"""Reserve items for orders."""

import threading


class Stock:
    """`load()` returns the number of items that are left and `save(number)` stores it."""

    def __init__(self, load, save):
        self.load = load
        self.save = save
        self.lock = threading.Lock()

    def reserve(self):
        """Take one item. Return False if none is left."""
        left = self.load()
        if left < 1:
            return False
        with self.lock:
            self.save(left - 1)
        return True
