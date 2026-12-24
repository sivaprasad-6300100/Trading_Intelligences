
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.instruments.models import Instrument
from apps.market_data.models import DailyPrice


def parse_decimal(value, field):
    try:
        number = Decimal(value.strip())
        if not number.is_finite() or number <= 0:
            raise ValueError(f"{field} must be positive")
        return number
    except (InvalidOperation, AttributeError):
        raise ValueError(f"Invalid {field}: {value}")


def parse_row(row):
    day = date.fromisoformat(row["TradDt"].strip())

    isin = row["ISIN"].strip().upper()
    symbol = row["TckrSymb"].strip().upper()
    series = row["SctySrs"].strip().upper()
    name = row["FininstrmNm"].strip()

    if len(isin) != 12 or not isin.isalnum():
        raise ValueError("Invalid ISIN")

    if not symbol:
        raise ValueError("Missing symbol")

    open_price = parse_decimal(row["OpnPric"], "open")
    high = parse_decimal(row["HghPric"], "high")
    low = parse_decimal(row["LwPric"], "low")
    close = parse_decimal(row["ClsPric"], "close")

    if high < max(open_price, low, close):
        raise ValueError("High price is inconsistent")

    if low > min(open_price, high, close):
        raise ValueError("Low price is inconsistent")

    previous = row["PrvsClsgPric"].strip()
    prev_close = (
        parse_decimal(previous, "previous close")
        if previous else None
    )

    volume = int(row["TtlTradgVol"].strip() or "0")
    if volume < 0:
        raise ValueError("Negative volume")

    return {
        "day": day,
        "isin": isin,
        "symbol": symbol,
        "series": series,
        "name": name,
        "open": open_price,
        "high": high,
        "low": low,
        "close": close,
        "prev_close": prev_close,
        "volume": volume,
    }


class Command(BaseCommand):
    help = "Import NSE CM equity (EQ series) Bhavcopy CSV data"

    def add_arguments(self, parser):
        parser.add_argument("path", help="Path to NSE Bhavcopy CSV")

    @transaction.atomic
    def handle(self, *args, **options):
        path = Path(options["path"])

        if not path.is_file():
            raise CommandError(f"CSV file not found: {path}")

        added = 0
        duplicates = 0
        rejected = 0
        filtered = 0

        required = {
            "TradDt", "Sgmt", "FinInstrmTp", "ISIN",
            "TckrSymb", "SctySrs", "FininstrmNm",
            "OpnPric", "HghPric", "LwPric", "ClsPric",
            "PrvsClsgPric", "TtlTradgVol",
        }

        with path.open(
            "r", encoding="utf-8-sig", newline=""
        ) as file:
            reader = csv.DictReader(file)

            missing = required - set(reader.fieldnames or [])
            if missing:
                raise CommandError(
                    "Missing CSV columns: " + ", ".join(sorted(missing))
                )

            for line, row in enumerate(reader, start=2):
                # Import only NSE cash-market equity shares.
                if (
                    row["Sgmt"].strip().upper() != "CM"
                    or row["FinInstrmTp"].strip().upper() != "STK"
                    or row["SctySrs"].strip().upper() != "EQ"
                ):
                    filtered += 1
                    continue

                try:
                    item = parse_row(row)

                    instrument, _ = Instrument.objects.get_or_create(
                        isin=item["isin"],
                        defaults={
                            "symbol": item["symbol"],
                            "exchange": "NSE",
                            "name": item["name"],
                            "series": item["series"],
                            "security_type": "EQUITY",
                        },
                    )

                    _, created = DailyPrice.objects.get_or_create(
                        instrument=instrument,
                        date=item["day"],
                        defaults={
                            "open": item["open"],
                            "high": item["high"],
                            "low": item["low"],
                            "close": item["close"],
                            "prev_close": item["prev_close"],
                            "volume": item["volume"],
                            "source": path.name,
                        },
                    )

                    if created:
                        added += 1
                    else:
                        duplicates += 1

                except (ValueError, KeyError, TypeError) as error:
                    rejected += 1
                    self.stderr.write(
                        f"Line {line} rejected: {error}"
                    )

        self.stdout.write(self.style.SUCCESS(
            f"Import finished. Added: {added}, "
            f"Duplicates: {duplicates}, "
            f"Filtered non-EQ rows: {filtered}, "
            f"Rejected: {rejected}"
        ))
