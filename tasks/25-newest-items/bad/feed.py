"""Prepare the news feed. Entries are in order, the newest one is last."""


def feed(entries, count):
    """Return the `count` newest entries with the newest one first."""
    newest = entries[-count:]
    return newest[::-1]
