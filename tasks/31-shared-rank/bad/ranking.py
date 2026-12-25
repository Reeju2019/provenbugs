"""Rank players by points."""


def ranking(points):
    """Return (rank, name) with the most points first."""
    names = sorted(points, key=lambda name: (-points[name], name))
    result = []
    position = 0
    for name in names:
        if not result or points[name] != points[result[-1][1]]:
            position += 1
        result.append((position, name))
    return result
