"""Tell whether a place is open. Hours are whole numbers from 0 to 23."""


def is_open(opens, closes, hour):
    """Return True from the opening hour until just before the closing hour."""
    return opens <= hour < closes
