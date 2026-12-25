from collections import Counter
from datetime import timedelta

from django.core.management.base import BaseCommand

from apps.market_data.models import DailyPrice


def weekdays_between(a, b):
    days = (a + timedelta(n) for n in range(1, (b - a).days))
    return [d for d in days if d.weekday() < 5]


class Command(BaseCommand):
    help = "Report missing days and suspicious prices. Changes nothing."

    def handle(self, *args, **options):
        rows = DailyPrice.objects.order_by("instrument__symbol", "date").values_list(
            "instrument__symbol", "date", "open", "high", "low", "close", "prev_close")
        per_day, per_stock = Counter(), Counter()
        bad, jumps, mismatches = [], [], []
        last = {}
        for symbol, day, o, h, l, c, prev in rows.iterator():
            per_day[day] += 1
            per_stock[symbol] += 1
            if min(o, h, l, c) <= 0 or h < max(o, c, l) or l > min(o, c, h):
                bad.append(f"{symbol} {day}")
            if prev and abs(c / prev - 1) > 0.2:
                jumps.append(f"{symbol} {day}: {prev:.2f} -> {c:.2f}")
            if symbol in last and prev:
                old_day, old_close = last[symbol]
                if not weekdays_between(old_day, day) and abs(prev / old_close - 1) > 0.01:
                    mismatches.append(f"{symbol} {day}: earlier close {old_close:.2f}, file says {prev:.2f}")
            last[symbol] = (day, c)

        if not per_day:
            self.stdout.write("No price data found.")
            return
        days = sorted(per_day)
        missing = [d for a, b in zip(days, days[1:]) for d in weekdays_between(a, b)]

        self.stdout.write(f"Stocks: {len(per_stock)}   Days loaded: {len(days)} ({days[0]} to {days[-1]})")
        for day in days[-10:]:
            self.stdout.write(f"  {day}: {per_day[day]} stocks")
        self.report("Weekdays with no data (holiday or missing file)", [str(d) for d in missing])
        self.report("Impossible prices", bad)
        self.report("Price moved more than 20% in a day", jumps)
        self.report("Previous close does not match (possible split or bonus)", mismatches)
        short = sum(n < 60 for n in per_stock.values())
        self.stdout.write(f"\nStocks with fewer than 60 days: {short}")

    def report(self, title, items):
        self.stdout.write(f"\n{title}: {len(items)}")
        for item in items[:10]:
            self.stdout.write(f"  {item}")