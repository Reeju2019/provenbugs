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
    email, _, signature = link.rpartition("|")
    return email if _same(signature, _sign(key, email)) else None


def _same(first, second):
    return hmac.compare_digest(first.encode(), second.encode())
