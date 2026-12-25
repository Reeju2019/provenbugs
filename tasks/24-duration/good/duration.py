"""Show how long a call took."""

from datetime import timedelta


def show(length: timedelta):
    """Return minutes and seconds, with hours when needed: 4:07 or 1:05:00."""
    minutes, seconds = divmod(int(length.total_seconds()), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02}:{seconds:02}"
    return f"{minutes}:{seconds:02}"
