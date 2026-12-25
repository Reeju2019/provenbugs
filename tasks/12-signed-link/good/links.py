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
    email, role, signature = link.rsplit("|", 2)
    expected = _sign(key, f"{email}|{role}")
    return (email, role) if hmac.compare_digest(signature, expected) else None
