"""Read customers from the database."""

COLUMNS = ("name", "since")


def customers(db):
    """Return the names of all customers."""
    return [row[0] for row in db.execute("SELECT name FROM customers ORDER BY name")]
