"""Decide when a room is too warm."""

DEFAULT_LIMIT = 30


def too_warm(degrees):
    """Return True above the limit."""
    return degrees > DEFAULT_LIMIT
