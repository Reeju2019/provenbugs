"""Write settings to the log. A setting is a text, a number or a group: a dictionary of settings."""

SECRET = {"password", "token"}


def line(settings):
    """Return the settings as one line for the log."""
    return f"settings: {_hide(settings)}"


def _hide(settings):
    hidden = {}
    for name, value in settings.items():
        if name in SECRET:
            value = "***"
        elif isinstance(value, dict):
            value = _hide(value)
        hidden[name] = value
    return hidden
