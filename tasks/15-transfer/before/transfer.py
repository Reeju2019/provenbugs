"""Move money between accounts. The database connection commits by hand."""


def transfer(db, sender, receiver, cents):
    """Move cents from one account to another."""
    _change(db, sender, -cents)
    _change(db, receiver, cents)
    db.commit()


def _change(db, account, cents):
    query = "UPDATE accounts SET cents = cents + ? WHERE id = ?"
    if db.execute(query, (cents, account)).rowcount != 1:
        raise LookupError(account)
