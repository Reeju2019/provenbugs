from chunks import chunks

assert chunks([], 4, 1) == []
words = list(range(10))
for size, overlap in ((4, 0), (4, 1), (4, 2), (3, 1)):
    parts = chunks(words, size, overlap)
    assert {w for part in parts for w in part} == set(words)
    assert all(len(part) <= size for part in parts)
