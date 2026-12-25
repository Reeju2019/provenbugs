from reset import Accounts

saved = []
accounts = Accounts(lambda user, password: saved.append((user, password)))
accounts.request("ada", "1234")
assert not accounts.reset("0000", "x")
assert accounts.reset("1234", "new")
assert not accounts.reset("1234", "stolen")
assert saved == [("ada", "new")]
