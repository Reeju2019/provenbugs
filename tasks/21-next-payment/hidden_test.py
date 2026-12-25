from datetime import date

from payments import payment

assert payment(date(2027, 1, 31), 1) == date(2027, 2, 28)
assert payment(date(2027, 10, 5), 3) == date(2028, 1, 5)
assert payment(date(2027, 10, 5), 2) == date(2027, 12, 5)
