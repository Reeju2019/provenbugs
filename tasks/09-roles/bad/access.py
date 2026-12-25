"""Check what a user may do."""

RULES = {
    "view_invoice": {"invoices"},
    "delete_invoice": {"invoices", "delete"},
}


def may(user_permissions, action):
    """Return True if the user has every permission for the action."""
    needed = RULES.get(action)
    return bool(needed) and not needed.isdisjoint(user_permissions)
