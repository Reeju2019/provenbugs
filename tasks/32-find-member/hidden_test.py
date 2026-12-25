from members import Members

members = Members()
members.add("Ada", "ada@example.org")
assert members.find("ada") == "ada@example.org"
assert members.find(" Ada") == "ada@example.org"
assert members.find("Bo") is None
members.add("Jan Weiß", "jan@example.org")
assert members.find("JAN WEISS") == "jan@example.org"
