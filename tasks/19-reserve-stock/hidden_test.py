import threading
from contextlib import suppress

from stock import Stock

left = [1]
start = threading.Barrier(5)
readers = threading.Barrier(2, timeout=1)


def load():
    number = left[0]
    # Let two unprotected reads see the last item together. With a correct lock,
    # only one reader can enter, so it must also be able to continue alone.
    if number:
        with suppress(threading.BrokenBarrierError):
            readers.wait()
    return number


def save(number):
    left[0] = number


stock = Stock(load, save)
results = []


def reserve():
    start.wait()
    results.append(stock.reserve())


threads = [threading.Thread(target=reserve) for _ in range(5)]
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()
assert sorted(results) == [False] * 4 + [True]
assert left == [0]
