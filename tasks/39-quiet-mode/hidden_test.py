from quiet import Sound

sound = Sound()
with sound.muted():
    assert not sound.on
assert sound.on
try:
    with sound.muted():
        raise KeyError
except KeyError:
    pass
assert sound.on
