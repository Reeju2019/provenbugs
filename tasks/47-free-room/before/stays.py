"""Stays in a holiday flat."""

from datetime import date
from typing import NamedTuple


class Stay(NamedTuple):
    """Guests leave in the morning of the last day, so new ones can arrive that day."""

    arrival: date
    departure: date


def nights(stay):
    """Return how many nights a stay has."""
    return (stay.departure - stay.arrival).days
