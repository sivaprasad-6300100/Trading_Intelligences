import json
from itertools import groupby

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.backtesting.engine import report, trades
from apps.market_data.models import DailyPrice


class Command(BaseCommand):
    help = "Test the signal rules on past prices."

    def handle(self, *args, **options):
        prices = DailyPrice.objects.order_by("instrument_id", "date").values_list(
            "instrument_id", "date", "open", "high", "low", "close")
        results = []
        for _, group in groupby(prices.iterator(), key=lambda r: r[0]):
            rows = [(r[1], *map(float, r[2:])) for r in group]
            results.extend(trades(rows))
        summary = report(results)
        (settings.BASE_DIR / "backtest_result.json").write_text(json.dumps(summary))
        for line in summary:
            self.stdout.write(str(line))
