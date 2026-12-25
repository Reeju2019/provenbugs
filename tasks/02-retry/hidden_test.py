from retry import call

calls = []


def broken():
    calls.append(1)
    raise OSError("down")


try:
    call(broken, attempts=3)
except OSError:
    pass
assert len(calls) == 3
assert call(lambda: "ok", attempts=1) == "ok"
