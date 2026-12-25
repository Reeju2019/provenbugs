from orders import Store

store = Store({"tea": 2, "salt": 1})
store.order(["tea", "salt"])
assert store.stock == {"tea": 1, "salt": 0}
for products in (["tea", "salt"], ["tea", "tea"]):
    try:
        store.order(products)
    except LookupError:
        pass
    assert store.stock == {"tea": 1, "salt": 0}
