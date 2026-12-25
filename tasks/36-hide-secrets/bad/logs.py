"""Write settings to the log."""

SECRET = {"password", "token"}


def line(settings):
    """Return the settings as one line for the log."""
    return f"settings: {_hide(settings)}"


def _hide(settings):
    hidden = dict(settings)
    for name in SECRET:
        if name in hidden:
            hidden[name] = "***"
    return hidden
