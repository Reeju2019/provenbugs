from datetime import datetime, timedelta, timezone

from days import visits_per_day

zone = timezone(timedelta(hours=5, minutes=30))
late = datetime(2027, 1, 1, 20, 0, tzinfo=timezone.utc).timestamp()
noon = datetime(2027, 1, 1, 6, 0, tzinfo=timezone.utc).timestamp()
assert visits_per_day([late, noon], zone) == {"2027-01-02": 1, "2027-01-01": 1}
