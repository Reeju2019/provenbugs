import threading
import time

from stock import Stock

left = [1]


def load():
    number = left[0]
    time.sleep(0.05)
    return number


def save(number):
    left[0] = number


stock = Stock(load, save)
results = []
threads = [threading.Thread(target=lambda: results.append(stock.reserve())) for _ in range(5)]
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()
assert sorted(results) == [False] * 4 + [True]
assert left == [0]
