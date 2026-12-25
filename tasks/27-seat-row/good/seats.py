"""Seats of the small hall. Seat numbers start at 1 and there are ten seats in a row."""

SEATS = range(1, 101)
PER_ROW = 10


def ticket(seat):
    """Return the text on the ticket."""
    if seat not in SEATS:
        raise ValueError(seat)
    row = (seat - 1) // PER_ROW + 1
    return f"Row {row}, seat {seat}"
