"""Remember when people were last active. Times are in seconds."""

LIMIT_MS = 30 * 60 * 1000  # the browser uses the same number


class Activity:
    """The last click of each user."""

    def __init__(self):
        self.last = {}

    def click(self, user, now):
        """Remember a click."""
        self.last[user] = now
