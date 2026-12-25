"""Show how long a call took."""

from datetime import timedelta


def show(length: timedelta):
    """Return minutes and seconds, such as 4:07."""
    minutes, seconds = divmod(int(length.total_seconds()), 60)
    return f"{minutes}:{seconds:02}"
