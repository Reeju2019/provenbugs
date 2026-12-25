"""Read customers from the database."""

COLUMNS = ("name", "since")


def customers(db, city, sort="name"):
    """Return the names of the customers in a city, sorted by a known column."""
    if sort not in COLUMNS:
        raise ValueError(sort)
    query = f"SELECT name FROM customers WHERE city = ? ORDER BY {sort}"
    return [row[0] for row in db.execute(query, (city,))]
