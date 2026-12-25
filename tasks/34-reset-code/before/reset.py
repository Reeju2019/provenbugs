"""Let people set a new password."""


class Accounts:
    """Passwords are stored elsewhere. `store(user, password)` saves one and never fails."""

    def __init__(self, store):
        self.store = store
        self.codes = {}

    def request(self, user, code):
        """Remember the code that was sent to the user."""
        self.codes[code] = user
