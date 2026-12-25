from seats import ticket

assert ticket(1) == "Row 1, seat 1"
assert ticket(10) == "Row 1, seat 10"
assert ticket(11) == "Row 2, seat 11"
assert ticket(100) == "Row 10, seat 100"
