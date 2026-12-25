"""Create and read signed invitation links."""

import hashlib
import hmac


def _sign(key, text):
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


def create(key, email, role):
    """Return an invitation for an email address and a role."""
    return f"{email}|{role}|{_sign(key, f'{email}|{role}')}"


def read(key, link):
    """Return (email, role), or None if the link was changed."""
    invitation, _, signature = link.rpartition("|")
    email, found, role = invitation.rpartition("|")
    return (email, role) if found and _same(signature, _sign(key, invitation)) else None


def _same(first, second):
    return hmac.compare_digest(first.encode(), second.encode())
