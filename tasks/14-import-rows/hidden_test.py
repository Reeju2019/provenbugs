from importer import read

assert read(["a;1", "b;2"]) == ([("a", 1.0), ("b", 2.0)], 0)
assert read(["a;1", "?", "b;x", "c;3"]) == ([("a", 1.0), ("c", 3.0)], 2)
