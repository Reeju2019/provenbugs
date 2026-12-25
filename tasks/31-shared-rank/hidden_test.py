from ranking import ranking

assert ranking({}) == []
assert ranking({"a": 1, "b": 5, "c": 3, "d": 3}) == [(1, "b"), (2, "c"), (2, "d"), (4, "a")]
