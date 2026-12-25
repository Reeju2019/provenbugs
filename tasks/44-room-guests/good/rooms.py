"""Rooms of a hotel."""


class Room:
    """A room with a number."""

    def __init__(self, number):
        self.number = number
        self.guests = []

    def enter(self, guest):
        """Add a guest, but only once."""
        if guest not in self.guests:
            self.guests.append(guest)
