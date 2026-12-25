from signout import Activity

activity = Activity()
activity.click("ada", 1000)
assert activity.signed_in("ada", 1000 + 29 * 60)
assert not activity.signed_in("ada", 1000 + 30 * 60)
assert not activity.signed_in("bo", 1000)
