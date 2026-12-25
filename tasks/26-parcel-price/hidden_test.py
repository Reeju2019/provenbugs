from parcels import price

assert [price(w) for w in (0.5, 2, 2.1, 5, 7, 10)] == [4, 4, 6, 6, 9, 9]
