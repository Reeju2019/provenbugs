from stock import Stock


class SlowLock:
    """Another order takes the last item while this one waits for the lock."""

    def __init__(self, stock):
        self.stock = stock

    def __enter__(self):
        self.stock.left -= 1

    def __exit__(self, *error):
        return False


stock = Stock(2)
assert stock.reserve()
stock.lock = SlowLock(stock)
assert not stock.reserve()
assert stock.left == 0
