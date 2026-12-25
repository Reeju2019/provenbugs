from basket import basket

assert basket(["tea", "salt", "tea"]) == (690, [])
assert basket(["tea", "gold"]) == (300, ["gold"])
