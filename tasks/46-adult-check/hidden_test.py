from datetime import date

from ages import may_buy

wine = {"adults_only": True}
born = date(2009, 3, 10)
assert may_buy({}, born, date(2020, 1, 1))
assert may_buy(wine, born, date(2027, 3, 10))
assert not may_buy(wine, born, date(2027, 3, 9))
