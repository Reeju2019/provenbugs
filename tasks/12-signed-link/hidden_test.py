from links import _sign, create, read

link = create(b"key", "a@example.org", "guest")
assert read(b"key", link) == ("a@example.org", "guest")
assert read(b"key", link.replace("guest", "admin")) is None
assert read(b"other", link) is None
assert read(b"key", "nonsense") is None
assert read(b"key", f"a@example.org|{_sign(b'key', 'a@example.org')}") is None
