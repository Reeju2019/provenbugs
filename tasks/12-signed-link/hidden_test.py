from links import create, read

link = create(b"key", "a@example.org", "guest")
assert read(b"key", link) == ("a@example.org", "guest")
assert read(b"key", link.replace("guest", "admin")) is None
assert read(b"other", link) is None
assert read(b"key", "nonsense") is None
