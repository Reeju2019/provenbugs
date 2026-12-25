from menu import menu

opened = []
buttons = menu(opened.append, ["home", "help"])
buttons["home"]()
buttons["help"]()
assert opened == ["home", "help"]
