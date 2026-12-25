"""Labels for charts."""


def label(day):
    """Return the month, such as 2026-12."""
    return f"{day.year}-{day.month:02}"


def week_label(day):
    """Return the international week, such as 2026-W53."""
    week = day.isocalendar().week
    return f"{day.year}-W{week:02}"
