"""Convert money with rates from a slow service."""


class Converter:
    """`fetch(source, target)` returns a rate."""

    def __init__(self, fetch):
        self.fetch = fetch

    def convert(self, amount, source, target):
        """Return the amount in the target currency."""
        return amount * self.fetch(source, target)
