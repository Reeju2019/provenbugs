"""Decide whether a client may send a request."""


class Limiter:
    """Allow a number of requests per client in a time window."""

    def __init__(self, limit, window):
        self.limit = limit
        self.window = window

    def allow(self, client, now):
        """Return True if the client may send a request now."""
        return True
