"""Import measurements from lines such as "kitchen;21.5"."""


def read(lines):
    """Return (room, degrees) for each line."""
    result = []
    for line in lines:
        room, degrees = line.split(";")
        result.append((room, float(degrees)))
    return result
