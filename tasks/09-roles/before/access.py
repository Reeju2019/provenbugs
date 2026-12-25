"""Check what a user may do."""

RULES = {"view_invoice": {"invoices"}}


def may(user_permissions, action):
    """Return True if the user has the permission for the action."""
    needed = RULES.get(action)
    return bool(needed) and next(iter(needed)) in user_permissions
