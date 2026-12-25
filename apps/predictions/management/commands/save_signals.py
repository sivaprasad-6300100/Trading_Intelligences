from itertools import groupby

from django.core.management.base import BaseCommand

from apps.indicators.calc import summarise
from apps.intelligence.signals import classify
from apps.market_data.models import DailyPrice
from apps.predictions.models import Prediction


class Command(BaseCommand):
    help = "Save the latest day's signals. Saved rows are never changed."

    def handle(self, *args, **options):
        latest = DailyPrice.objects.order_by("-date").values_list("date", flat=True).first()
        if not latest:
            self.stdout.write("No price data found.")
            return
        done = set(Prediction.objects.filter(date=latest).values_list("instrument_id", flat=True))
        prices = DailyPrice.objects.order_by("instrument_id", "date").values_list(
            "instrument_id", "date", "high", "low", "close")
        new = []
        for stock_id, group in groupby(prices.iterator(), key=lambda r: r[0]):
            group = list(group)
            if group[-1][1] != latest or stock_id in done:
                continue
            signal, reason = classify(summarise([(float(r[2]), float(r[3]), float(r[4])) for r in group]))
            new.append(Prediction(instrument_id=stock_id, date=latest, signal=signal,
                                  reason=reason, close=group[-1][4]))
        Prediction.objects.bulk_create(new)
        self.stdout.write(f"Saved {len(new)} predictions for {latest}, already saved {len(done)}")
