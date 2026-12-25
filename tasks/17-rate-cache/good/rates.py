"""Convert money with rates from a slow service."""


class Converter:
    """`fetch(source, target)` returns a rate."""

    def __init__(self, fetch):
        self.fetch = fetch
        self.rates = {}

    def convert(self, amount, source, target):
        """Return the amount in the target currency."""
        key = (source, target)
        if key not in self.rates:
            self.rates[key] = self.fetch(source, target)
        return amount * self.rates[key]
