"""Keep track of who is signed in."""


class Sessions:
    """Each session is a dictionary with "user" and "expires"."""

    def __init__(self):
        self.items = []

    def add(self, user, expires):
        """Remember a session."""
        self.items.append({"user": user, "expires": expires})
