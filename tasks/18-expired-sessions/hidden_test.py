from sessions import Sessions

sessions = Sessions()
for user, expires in (("a", 1), ("b", 2), ("c", 9)):
    sessions.add(user, expires)
sessions.clean(5)
assert [item["user"] for item in sessions.items] == ["c"]
