from ratings import overall

assert overall({}) is None
assert overall({"a": [5], "b": [1, 1, 1]}) == 2
assert overall({"a": [4], "b": []}) == 4
