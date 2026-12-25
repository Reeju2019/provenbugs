"""Rank players by points."""


def ranking(points):
    """Return (rank, name) with the most points first."""
    names = sorted(points, key=lambda name: (-points[name], name))
    return list(enumerate(names, 1))
