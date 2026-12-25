"""Remember when people were last active. Times are in seconds."""

LIMIT_MS = 30 * 60 * 1000  # the browser uses the same number


class Activity:
    """The last click of each user."""

    def __init__(self):
        self.last = {}

    def click(self, user, now):
        """Remember a click."""
        self.last[user] = now

    def signed_in(self, user, now):
        """Return True if the last click is less than the limit ago."""
        if user not in self.last:
            return False
        return (now - self.last[user]) * 1000 < LIMIT_MS
