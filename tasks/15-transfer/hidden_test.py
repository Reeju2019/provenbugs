import sqlite3

from transfer import transfer

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE accounts (id, cents)")
db.executemany("INSERT INTO accounts VALUES (?, ?)", [(1, 100), (2, 0)])
db.commit()
transfer(db, 1, 2, 30)
try:
    transfer(db, 1, 99, 50)
except LookupError:
    pass
db.rollback()
assert db.execute("SELECT cents FROM accounts ORDER BY id").fetchall() == [(70,), (30,)]
