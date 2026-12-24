from pathlib import Path

files = {}

for app in ("instruments", "market_data"):
    files[f"apps/{app}/__init__.py"] = ""
    files[f"apps/{app}/migrations/__init__.py"] = ""
    files[f"apps/{app}/apps.py"] = f'''from django.apps import AppConfig


class Config(AppConfig):
    name = "apps.{app}"
'''

files["apps/instruments/models.py"] = '''from django.db import models


class Instrument(models.Model):
    isin = models.CharField(max_length=12, unique=True)
    symbol = models.CharField(max_length=30, db_index=True)
    exchange = models.CharField(max_length=10, default="NSE")
    name = models.CharField(max_length=200, blank=True)
    series = models.CharField(max_length=10, blank=True)
    sector = models.CharField(max_length=100, blank=True)
    security_type = models.CharField(max_length=20, default="UNVERIFIED")

    def __str__(self):
        return self.symbol
'''

files["apps/market_data/models.py"] = '''from django.db import models


class DailyPrice(models.Model):
    instrument = models.ForeignKey("instruments.Instrument", on_delete=models.CASCADE, related_name="prices")
    date = models.DateField()
    open = models.DecimalField(max_digits=14, decimal_places=4)
    high = models.DecimalField(max_digits=14, decimal_places=4)
    low = models.DecimalField(max_digits=14, decimal_places=4)
    close = models.DecimalField(max_digits=14, decimal_places=4)
    prev_close = models.DecimalField(max_digits=14, decimal_places=4, null=True)
    volume = models.BigIntegerField()
    source = models.CharField(max_length=200)
    imported_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["instrument", "date"], name="one_price_per_day")]
'''

files["apps/market_data/management/__init__.py"] = ""
files["apps/market_data/management/commands/__init__.py"] = ""
files["apps/market_data/management/commands/import_prices.py"] = '''import csv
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
'''

files["config/urls.py"] = '''from django.db import connection
from django.http import JsonResponse
from django.urls import path
from django.utils import timezone

from apps.instruments.models import Instrument


def health(request):
    return JsonResponse([{
        "time": timezone.localtime().strftime("%d-%m-%Y %H:%M:%S"),
        "level": "OK",
        "message": f"Django is running. Database: {connection.vendor}.",
    }], safe=False)


def universe(request):
    rows = []
    for stock in Instrument.objects.order_by("symbol"):
        last = stock.prices.order_by("-date").first()
        rows.append({
            "symbol": stock.symbol, "isin": stock.isin, "sector": stock.sector or None,
            "close": float(last.close) if last else None,
            "volume": last.volume if last else None,
        })
    return JsonResponse(rows, safe=False)


urlpatterns = [path("api/health/", health), path("api/universe/", universe)]
'''

files["test_prices.csv"] = """date,symbol,isin,name,series,open,high,low,close,prev_close,volume
2026-01-05,TESTCO,TEST00000001,Test Company (not real),EQ,100,105,99,104,100,1000
2026-01-06,TESTCO,TEST00000001,Test Company (not real),EQ,104,101,99,100,104,1200
"""

if not Path("manage.py").is_file():
    raise SystemExit("Run this inside the backend folder.")

for name, text in files.items():
    p = Path(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")

settings = Path("config/settings.py")
text = settings.read_text(encoding="utf-8")
if "apps.instruments" not in text:
    if '"rest_framework",' not in text:
        raise SystemExit("Could not find rest_framework in settings.py")
    text = text.replace('"rest_framework",', '"rest_framework",\n    "apps.instruments",\n    "apps.market_data",', 1)
    settings.write_text(text, encoding="utf-8")

print("Phase 3 files created.")
