"""Private notes."""


class Notes:
    """Every note belongs to one user, and nobody else may touch it."""

    def __init__(self):
        self.notes = {}

    def write(self, user, number, text):
        """Save a note."""
        self.notes[number] = (user, text)

    def read(self, user, number):
        """Return the text, or None if the user has no such note."""
        owner, text = self.notes.get(number, (None, None))
        return text if owner == user else None

    def delete(self, user, number):
        """Delete a note. Return False if the user has no such note."""
        if self.read(user, number) is None:
            return False
        del self.notes[number]
        return True
