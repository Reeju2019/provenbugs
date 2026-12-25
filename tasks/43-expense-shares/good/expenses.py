"""Read expenses."""


def amounts(lines):
    """Yield the amount of each line, such as "rent 700", one after another."""
    for line in lines:
        yield float(line.split()[-1])


def total(lines):
    """Return the sum of all amounts."""
    return sum(amounts(lines))


def shares(lines):
    """Return each amount as a part of the sum."""
    values = list(amounts(lines))
    whole = sum(values)
    return [value / whole if whole else 0 for value in values]
