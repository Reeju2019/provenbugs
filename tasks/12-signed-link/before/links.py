"""Create and read signed invitation links."""

import hashlib
import hmac


def _sign(key, text):
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


def create(key, email):
    """Return an invitation for an email address."""
    return f"{email}|{_sign(key, email)}"


def read(key, link):
    """Return the email address, or None if the link was changed."""
    email, signature = link.rsplit("|", 1)
    return email if hmac.compare_digest(signature, _sign(key, email)) else None
