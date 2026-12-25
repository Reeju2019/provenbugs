from feed import feed

assert feed([1, 2, 3], 2) == [3, 2]
assert feed([1, 2, 3], 9) == [3, 2, 1]
assert feed([1, 2, 3], 0) == []
