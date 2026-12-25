from invoice import total

assert total([]) == 0
assert total([(2, 1000)]) == 2380
assert total([(1, 3), (1, 3), (1, 3)]) == 11
