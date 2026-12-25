from datetime import timedelta

from duration import show

assert show(timedelta(minutes=4, seconds=7)) == "4:07"
assert show(timedelta(minutes=65)) == "1:05:00"
assert show(timedelta(hours=25)) == "25:00:00"
