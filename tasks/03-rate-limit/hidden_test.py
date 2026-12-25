from limiter import Limiter

limiter = Limiter(limit=2, window=60)
assert [limiter.allow("a", t) for t in (0, 1, 2)] == [True, True, False]
assert limiter.allow("b", 2)
assert limiter.allow("a", 60)
