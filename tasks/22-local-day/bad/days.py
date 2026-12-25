"""Count visits for the chart. Times are seconds since 1970."""

from collections import Counter
from datetime import datetime, timezone


def visits_per_day(times, zone):
    """Return how many visits each day had, by the day in the given zone."""
    days = (datetime.fromtimestamp(t, timezone.utc).replace(tzinfo=zone) for t in times)
    return Counter(day.date().isoformat() for day in days)
