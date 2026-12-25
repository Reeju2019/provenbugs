from hours import is_open

assert is_open(9, 17, 9) and not is_open(9, 17, 17)
assert [h for h in range(24) if is_open(18, 2, h)] == [0, 1, 18, 19, 20, 21, 22, 23]
