"""Count visits for the chart. Times are seconds since 1970."""

from collections import Counter
from datetime import datetime, timezone


def visits_per_day(times):
    """Return how many visits each day had, by UTC day."""
    days = (datetime.fromtimestamp(t, timezone.utc) for t in times)
    return Counter(day.date().isoformat() for day in days)
