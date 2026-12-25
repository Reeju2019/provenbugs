from rooms import Room

first, second = Room(1), Room(2)
first.enter("ada")
first.enter("ada")
assert first.guests == ["ada"]
assert second.guests == []
