from bookings import blocks

assert blocks([(3, 5), (1, 4)]) == [(1, 5)]
assert blocks([(1, 9), (2, 3)]) == [(1, 9)]
assert blocks([(1, 2), (4, 5)]) == [(1, 2), (4, 5)]
