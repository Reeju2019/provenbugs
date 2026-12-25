"""Prepare the news feed. Entries are in order, the newest one is last."""


def feed(entries, count):
    """Return the `count` newest entries with the newest one first."""
    newest = entries[max(len(entries) - count, 0) :]
    return newest[::-1]
