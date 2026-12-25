"""Rank players by points."""


def ranking(points):
    """Return (rank, name) with the most points first."""
    names = sorted(points, key=lambda name: (-points[name], name))
    result = []
    for position, name in enumerate(names, 1):
        if result and points[name] == points[result[-1][1]]:
            position = result[-1][0]
        result.append((position, name))
    return result
