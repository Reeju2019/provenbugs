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


def is_free(stays, wish):
    """Return True if the wish does not overlap with another stay."""
    return all(wish.departure <= s.arrival or wish.arrival >= s.departure for s in stays)
