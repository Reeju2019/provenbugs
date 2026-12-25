"""Read expenses."""


def amounts(lines):
    """Yield the amount of each line, such as "rent 700", one after another."""
    for line in lines:
        yield float(line.split()[-1])


def total(lines):
    """Return the sum of all amounts."""
    return sum(amounts(lines))
