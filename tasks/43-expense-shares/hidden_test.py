from expenses import shares

assert shares(["rent 75", "food 25"]) == [0.75, 0.25]
assert shares([]) == []
assert shares(["food 0"]) == [0]
