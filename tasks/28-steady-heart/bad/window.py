"""Keep the latest measurements."""


class Window:
    """The latest `size` values."""

    def __init__(self, size):
        self.size = size
        self.values = []

    def add(self, value):
        """Add a value and drop the oldest one if there are too many."""
        self.values.append(value)
        self.values = self.values[-self.size :]

    def average(self):
        """Return the average, or None until the window is full."""
        if len(self.values) <= self.size:
            return None
        return sum(self.values) / self.size
