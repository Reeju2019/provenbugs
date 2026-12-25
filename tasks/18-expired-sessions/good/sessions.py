"""Keep track of who is signed in."""


class Sessions:
    """Each session is a dictionary with "user" and "expires"."""

    def __init__(self):
        self.items = []

    def add(self, user, expires):
        """Remember a session."""
        self.items.append({"user": user, "expires": expires})

    def clean(self, now):
        """Remove every session that has expired."""
        for item in list(self.items):
            if item["expires"] <= now:
                self.items.remove(item)
