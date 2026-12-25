"""Build the menu."""


def menu(show):
    """Return the buttons. `show(page)` opens a page."""
    return {"home": lambda: show("home")}
