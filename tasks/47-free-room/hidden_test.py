from datetime import date

from stays import Stay, is_free


def stay(first, last):
    return Stay(date(2027, 5, first), date(2027, 5, last))


assert is_free([stay(1, 5)], stay(5, 8))
assert is_free([stay(5, 8)], stay(1, 5))
assert not is_free([stay(1, 5)], stay(4, 6))
assert not is_free([stay(1, 9)], stay(3, 4))
