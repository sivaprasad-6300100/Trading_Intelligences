import json
from itertools import groupby

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.market_data.models import DailyPrice
from apps.predictions.accuracy import report, samples


class Command(BaseCommand):
    help = "Test how often past signals were right."

    def handle(self, *args, **options):
        prices = DailyPrice.objects.order_by("instrument_id", "date").values_list(
            "instrument_id", "date", "high", "low", "close")
        found = []
        for _, group in groupby(prices.iterator(), key=lambda r: r[0]):
            found.extend(samples([(r[1], *map(float, r[2:])) for r in group]))
        summary = report(found)
        (settings.BASE_DIR / "accuracy_result.json").write_text(json.dumps(summary))
        for line in summary:
            self.stdout.write(str(line))
