"""Prepare bookings for the calendar."""


def blocks(bookings):
    """Return (start, end) blocks in order, with overlapping bookings merged."""
    merged = []
    for start, end in sorted(bookings):
        if merged and start <= merged[-1][1]:
            first, latest = merged[-1]
            merged[-1] = (first, max(latest, end))
        else:
            merged.append((start, end))
    return merged
