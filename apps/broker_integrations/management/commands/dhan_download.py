"""Download daily prices for stocks already in the database (needs Dhan Data API)."""
import csv
import io
import time
from datetime import date, datetime, timedelta, timezone
from urllib.request import urlopen

from django.core.management.base import BaseCommand, CommandError

from apps.broker_integrations.dhan import DhanError, call
from apps.instruments.models import Instrument
from apps.market_data.models import DailyPrice

LIST_URL = "https://images.dhan.co/api-data/api-scrip-master.csv"
IST = timezone(timedelta(hours=5, minutes=30))


def security_ids():
    with urlopen(LIST_URL, timeout=120) as response:
        text = io.TextIOWrapper(response, encoding="utf-8-sig", newline="")
        return {r["SEM_TRADING_SYMBOL"]: r["SEM_SMST_SECURITY_ID"] for r in csv.DictReader(text)
                if r["SEM_EXM_EXCH_ID"] == "NSE" and r["SEM_SEGMENT"] == "E"
                and r["SEM_SERIES"] == "EQ"}


def save(stock, data):
    """Add missing days only. Prices already imported are never changed."""
    have = set(stock.prices.values_list("date", flat=True))
    new = []
    for ts, o, h, low, c, v in zip(data["timestamp"], data["open"], data["high"],
                                   data["low"], data["close"], data["volume"]):
        day = datetime.fromtimestamp(ts, IST).date()
        if day in have or low <= 0 or h < max(o, c, low) or low > min(o, c):
            continue
        have.add(day)
        new.append(DailyPrice(instrument=stock, date=day, open=o, high=h, low=low,
                              close=c, volume=int(v), source="dhan"))
    DailyPrice.objects.bulk_create(new)
    return len(new)


class Command(BaseCommand):
    help = "Example: py manage.py dhan_download RELIANCE TCS --days 730"

    def add_arguments(self, parser):
        parser.add_argument("symbols", nargs="*", help="Leave empty for all your stocks")
        parser.add_argument("--days", type=int, default=730, help="Calendar days back")

    def handle(self, *args, symbols, days, **options):
        stocks = Instrument.objects.order_by("symbol")
        if symbols:
            stocks = stocks.filter(symbol__in=[s.upper() for s in symbols])
        if not stocks:
            raise CommandError("No matching stocks. Import an NSE price file first.")
        try:
            if call("profile").get("dataPlan") != "Active":
                raise CommandError("Your Dhan Data API plan isn't active, so history "
                                   "can't be downloaded yet.")
        except DhanError as error:
            raise CommandError(str(error))
        ids, added, skipped, failures = security_ids(), 0, 0, 0
        for number, stock in enumerate(stocks, start=1):
            if stock.symbol not in ids:
                skipped += 1
                continue
            try:
                added += save(stock, call("charts/historical", {
                    "securityId": ids[stock.symbol], "exchangeSegment": "NSE_EQ",
                    "instrument": "EQUITY", "expiryCode": 0,
                    "fromDate": str(date.today() - timedelta(days)),
                    "toDate": str(date.today())}))
                failures = 0
            except (DhanError, KeyError) as error:
                skipped, failures = skipped + 1, failures + 1
                self.stderr.write(f"{stock.symbol}: {error}")
                if failures == 5:
                    self.stderr.write("Stopped after 5 failures in a row.")
                    break
            if number % 100 == 0:
                self.stdout.write(f"{number} stocks checked, {added} days added")
            time.sleep(0.25)  # stay under Dhan's rate limit
        self.stdout.write(f"Finished. Days added: {added}. Stocks skipped: {skipped}.")
