"""Build the menu."""


def menu(show, pages):
    """Return a button for each page. `show(page)` opens a page."""
    buttons = {}
    for page in pages:
        buttons[page] = lambda: show(page)
    return buttons
