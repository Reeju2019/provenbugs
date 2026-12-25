"""Prepare the news feed. Entries are in order, the newest one is last."""


def feed(entries):
    """Return the entries with the newest one first."""
    return entries[::-1]
