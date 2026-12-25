"""Reserve items for orders."""

import threading


class Stock:
    """The number of items that are left."""

    def __init__(self, left):
        self.left = left
        self.lock = threading.Lock()

    def reserve(self):
        """Take one item. Return False if none is left."""
        if self.left < 1:
            return False
        with self.lock:
            self.left -= 1
        return True
