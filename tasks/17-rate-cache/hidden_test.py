from rates import Converter

calls = []


def fetch(source, target):
    calls.append((source, target))
    return {"USD": 2, "INR": 90}[target]


converter = Converter(fetch)
assert converter.convert(10, "EUR", "USD") == 20
assert converter.convert(10, "EUR", "USD") == 20
assert len(calls) == 1
assert converter.convert(1, "EUR", "INR") == 90
