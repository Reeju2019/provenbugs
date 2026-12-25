import sqlite3

from customers import customers

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE customers (name, city, since)")
db.executemany(
    "INSERT INTO customers VALUES (?, ?, ?)",
    [("Bo", "Kiel", 2019), ("Al", "Bonn", 2020), ("Cy", "Kiel", 2015)],
)
assert customers(db, "Kiel") == ["Bo", "Cy"]
assert customers(db, "Kiel", "since") == ["Cy", "Bo"]
assert customers(db, "' OR '1'='1") == []
