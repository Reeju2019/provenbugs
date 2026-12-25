from datetime import date

from weeks import week_label

assert week_label(date(2026, 12, 25)) == "2026-W52"
assert week_label(date(2027, 1, 1)) == "2026-W53"
assert week_label(date(2027, 1, 4)) == "2027-W01"
