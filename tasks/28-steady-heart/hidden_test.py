from window import Window

window = Window(2)
window.add(60)
assert window.average() is None
window.add(70)
assert window.average() == 65
window.add(80)
assert window.average() == 75
