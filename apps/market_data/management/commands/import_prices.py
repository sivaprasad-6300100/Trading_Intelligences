import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.instruments.models import Instrument
from apps.market_data.models import DailyPrice

REQUIRED = ["date", "symbol", "isin", "name", "series", "open", "high", "low", "close", "prev_close", "volume"]


def clean(row):
    day = date.fromisoformat(row["date"].strip())
    if day > date.today():
        raise ValueError("date is in the future")
    isin = row["isin"].strip().upper()
    symbol = row["symbol"].strip().upper()
    if len(isin) != 12 or not isin.isalnum() or not symbol:
        raise ValueError("bad ISIN or symbol")
    o, h, l, c = (Decimal(row[k].strip()) for k in ("open", "high", "low", "close"))
    if not all(x.is_finite() and x > 0 for x in (o, h, l, c)):
        raise ValueError("prices must be above zero")
    if h < max(o, c, l) or l > min(o, c, h):
        raise ValueError("high or low does not match open and close")
    volume = int(row["volume"])
    if volume < 0:
        raise ValueError("volume is negative")
    prev = row["prev_close"].strip()
    return isin, symbol, day, dict(open=o, high=h, low=l, close=c, volume=volume,
                                   prev_close=Decimal(prev) if prev else None)


class Command(BaseCommand):
    help = "Import daily prices from an authorised CSV file."

    def add_arguments(self, parser):
        parser.add_argument("path")

    def handle(self, *args, **options):
        path = Path(options["path"])
        if not path.is_file():
            raise CommandError(f"File not found: {path}")
        added = skipped = rejected = 0
        with path.open(newline="", encoding="utf-8-sig") as f, transaction.atomic():
            reader = csv.DictReader(f)
            missing = set(REQUIRED) - set(reader.fieldnames or [])
            if missing:
                raise CommandError(f"Missing columns: {', '.join(sorted(missing))}")
            for line, row in enumerate(reader, start=2):
                try:
                    isin, symbol, day, values = clean(row)
                except (ValueError, ArithmeticError, AttributeError, TypeError) as e:
                    rejected += 1
                    self.stderr.write(f"Line {line} rejected: {e}")
                    continue
                stock, _ = Instrument.objects.get_or_create(isin=isin, defaults={
                    "symbol": symbol, "name": row["name"].strip(), "series": row["series"].strip()})
                _, created = DailyPrice.objects.get_or_create(
                    instrument=stock, date=day, defaults={**values, "source": path.name})
                added += created
                skipped += not created
        self.stdout.write(f"Added {added}, already present {skipped}, rejected {rejected}")
