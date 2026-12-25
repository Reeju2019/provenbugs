import sqlite3

from customers import customers

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE customers (name, city)")
db.executemany("INSERT INTO customers VALUES (?, ?)", [("Bo", "Kiel"), ("Al", "Bonn")])
assert customers(db, "Kiel") == ["Bo"]
assert customers(db, "' OR '1'='1") == []
