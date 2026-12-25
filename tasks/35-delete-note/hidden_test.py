from notes import Notes

notes = Notes()
notes.write("ada", 1, "secret")
assert not notes.delete("bo", 1)
assert notes.read("ada", 1) == "secret"
assert notes.delete("ada", 1)
assert not notes.delete("ada", 1)
