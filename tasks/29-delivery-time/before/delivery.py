"""Plan deliveries by bike."""

from math import hypot

SPEED = 15  # kilometres per hour
KITCHEN = 10  # minutes


def distance(start, end):
    """Return the kilometres between two points on the city grid."""
    return hypot(end[0] - start[0], end[1] - start[1])
