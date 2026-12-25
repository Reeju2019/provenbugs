"""Keep the members of a club."""


class Members:
    """Members and their email address."""

    def __init__(self):
        self.emails = {}

    def add(self, name, email):
        """Add a member. "ADA " and "ada" are the same person."""
        self.emails[name.strip().casefold()] = email
