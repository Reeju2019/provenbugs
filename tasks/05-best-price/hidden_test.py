from price import price

assert price(1000, voucher=50, member=True) == 900
assert price(1000, voucher=300, member=True) == 700
assert price(1000, voucher=300) == 700
