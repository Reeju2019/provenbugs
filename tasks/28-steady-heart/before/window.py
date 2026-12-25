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
        """Return the average of the values, or None without values."""
        return sum(self.values) / len(self.values) if self.values else None
