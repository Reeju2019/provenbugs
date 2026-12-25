"""Decide when a room is too warm."""

DEFAULT_LIMIT = 30


def too_warm(room, degrees, limits):
    """Return True above the limit of the room, or above the default."""
    limit = limits.get(room)
    if limit is None:
        limit = DEFAULT_LIMIT
    return degrees > limit
