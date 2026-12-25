"""Decide whether a client may send a request."""


class Limiter:
    """Allow a number of requests per client in a time window."""

    def __init__(self, limit, window):
        self.limit = limit
        self.window = window
        self.seen = {}

    def allow(self, client, now):
        """Return True if the client may send a request now."""
        recent = [t for t in self.seen.get(client, []) if t > now - self.window]
        allowed = len(recent) <= self.limit
        if allowed:
            recent.append(now)
        self.seen[client] = recent
        return allowed
