"""Page through a list of results."""


def page(items, number, size=20):
    """Return one page. The first page is number 1."""
    if number < 1 or size < 1:
        raise ValueError("number and size start at 1")
    start = (number - 1) * size
    return items[start : start + size]


def last_page(total, size=20):
    """Return the number of the last page. An empty list still has page 1."""
    if total < 0 or size < 1:
        raise ValueError("total starts at 0 and size at 1")
    return max(1, (total + size - 1) // size)
