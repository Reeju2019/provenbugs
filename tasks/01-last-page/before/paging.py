"""Page through a list of results."""


def page(items, number, size=20):
    """Return one page. The first page is number 1."""
    if number < 1 or size < 1:
        raise ValueError("number and size start at 1")
    start = (number - 1) * size
    return items[start : start + size]
