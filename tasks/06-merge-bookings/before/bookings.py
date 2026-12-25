"""Prepare bookings for the calendar."""


def blocks(bookings):
    """Return the bookings as (start, end) in order of their start."""
    return sorted(bookings)
