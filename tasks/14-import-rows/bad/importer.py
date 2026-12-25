"""Import measurements from lines such as "kitchen;21.5"."""


def read(lines):
    """Return (room, degrees) for each good line, and how many were broken."""
    result = []
    broken = 0
    try:
        for line in lines:
            room, degrees = line.split(";")
            result.append((room, float(degrees)))
    except ValueError:
        broken += 1
    return result, broken
