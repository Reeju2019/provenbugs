from alerts import too_warm

assert too_warm("hall", 31, {})
assert not too_warm("hall", 29, {})
assert too_warm("freezer", 5, {"freezer": 0})
