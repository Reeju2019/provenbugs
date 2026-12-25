from versions import listing

assert listing([("a", "1.2"), ("a", "1.3")]) == [("a", "1.3")]
assert listing([("a", "1.10"), ("a", "1.9")]) == [("a", "1.10")]
