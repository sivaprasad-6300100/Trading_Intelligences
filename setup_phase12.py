"""Phase 12: read-only Dhan connection. Run from the backend folder."""
from pathlib import Path

FILES = {}
FILES["apps/broker_integrations/apps.py"] = r'''from django.apps import AppConfig


class BrokerIntegrationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.broker_integrations"
'''
FILES["apps/broker_integrations/dhan.py"] = r'''"""Read-only Dhan client. There is deliberately no order function here."""
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from dotenv import dotenv_values

API = "https://api.dhan.co/v2/"
ALLOWED = {"profile", "fundlimit", "holdings", "charts/historical"}


class DhanError(Exception):
    pass


def keys():
    # Read on every call, so a new daily token works without a restart.
    values = dict(os.environ)
    for folder in (settings.BASE_DIR.parent, settings.BASE_DIR):
        values.update(dotenv_values(folder / ".env"))
    client = (values.get("DHAN_CLIENT_ID") or "").strip()
    token = (values.get("DHAN_ACCESS_TOKEN") or "").strip()
    if not client or not token:
        raise DhanError("Add DHAN_CLIENT_ID and DHAN_ACCESS_TOKEN to your .env file.")
    return client, token


def call(path, body=None):
    if path not in ALLOWED:
        raise DhanError("This app only reads data from Dhan.")
    client, token = keys()
    request = Request(API + path, data=json.dumps(body).encode() if body else None,
                      headers={"access-token": token, "client-id": client,
                               "Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as error:
        try:
            detail = json.load(error)
            text = f"{detail.get('errorCode', '')} {detail.get('errorMessage', '')}".strip()
        except (ValueError, AttributeError):
            text = ""
        raise DhanError(f"Dhan refused the request ({error.code}). {text}")
    except (URLError, TimeoutError, ValueError):
        raise DhanError("Couldn't reach Dhan. Check your internet connection.")
'''

FILES["apps/broker_integrations/views.py"] = r'''from django.http import JsonResponse

from .dhan import DhanError, call


def broker(request):
    result = {"connected": False, "message": "", "holdings": [], "cash": None}
    try:
        profile = call("profile")
        result.update(connected=True, dataPlan=profile.get("dataPlan"),
                      validity=profile.get("tokenValidity"))
    except DhanError as error:
        result["message"] = str(error)
        return JsonResponse(result)
    try:
        funds = call("fundlimit")
        result["cash"] = funds.get("availabelBalance", funds.get("availableBalance"))
    except DhanError as error:
        result["message"] = f"Funds: {error}"
    try:
        result["holdings"] = [{"symbol": h.get("tradingSymbol"), "quantity": h.get("totalQty"),
                               "average": h.get("avgCostPrice")} for h in call("holdings")]
    except DhanError as error:
        if "DH-1111" not in str(error):  # DH-1111: no holdings
            result["message"] = f"Holdings: {error}"
    return JsonResponse(result)
'''

FILES["apps/broker_integrations/management/__init__.py"] = ""
FILES["apps/broker_integrations/management/commands/__init__.py"] = ""
FILES["apps/broker_integrations/management/commands/dhan_download.py"] = r'''"""Download daily prices for stocks already in the database (needs Dhan Data API)."""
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
'''

FILES["apps/broker_integrations/tests.py"] = r'''from unittest.mock import patch

from django.test import TestCase

from apps.instruments.models import Instrument

from .dhan import DhanError, call
from .management.commands.dhan_download import save


class DhanTests(TestCase):
    def test_orders_are_blocked(self):
        with self.assertRaises(DhanError):
            call("orders", {"quantity": 1})

    def test_save_skips_duplicates_and_bad_rows(self):
        stock = Instrument.objects.create(isin="INE000000001", symbol="TEST")
        data = {"timestamp": [1767205800, 1767292200], "open": [10, 10], "high": [11, 5],
                "low": [9, 9], "close": [10, 10], "volume": [1, 1]}
        self.assertEqual((save(stock, data), save(stock, data)), (1, 0))
        self.assertEqual(str(stock.prices.get().date), "2026-01-01")

    def test_screen_data(self):
        answers = {"profile": {"dataPlan": "Deactive"}, "fundlimit": {"availabelBalance": 5},
                   "holdings": []}
        with patch("apps.broker_integrations.views.call", side_effect=answers.get):
            data = self.client.get("/api/broker/").json()
        self.assertEqual((data["connected"], data["cash"]), (True, 5))
'''

SCREEN = r'''import { useEffect, useState } from "react";
import DataTable from "../components/DataTable.jsx";
import { getJson } from "../services/api.js";

export default function Broker() {
  const [data, setData] = useState(null);
  const [message, setMessage] = useState("Checking Dhan...");

  useEffect(() => {
    getJson("broker/")
      .then((d) => { setData(d); setMessage(d.message); })
      .catch(() => setMessage("Couldn't load. Start the Django server, then reload."));
  }, []);

  const rows = (data?.holdings ?? []).map((h) => ({
    Symbol: h.symbol, Quantity: h.quantity, "Average cost": h.average,
  }));

  return (
    <>
      <p role="status">{message}</p>
      {data?.connected && (
        <>
          <p>Connected to Dhan (read only). Available cash: ₹{data.cash ?? "-"}</p>
          <p>Data API: {data.dataPlan === "Active" ? "active" : "not active, so no price download yet"}.
            Token valid until: {data.validity ?? "-"}</p>
          <h2>Holdings</h2>
          <DataTable columns={["Symbol", "Quantity", "Average cost"]} rows={rows} empty="No holdings found." />
        </>
      )}
    </>
  );
}
'''


def change(path, old, new, marker):
    text = path.read_text(encoding="utf-8")
    if marker in text:
        return
    if old not in text:
        raise SystemExit(f"Stopped: {path} is different from what I expected. Nothing was changed.")
    edits[path] = edits.get(path, text).replace(old, new, 1)


root = Path.cwd()
web = root.parent / "frontend" / "src"
if not (root / "manage.py").is_file() or not (web / "App.jsx").is_file():
    raise SystemExit("Run this inside the backend folder, with the frontend folder beside it.")

edits = {}
settings, urls, app = root / "config/settings.py", root / "config/urls.py", web / "App.jsx"
change(settings, '"apps.backtesting",', '"apps.backtesting",\n    "apps.broker_integrations",',
       '"apps.broker_integrations"')
change(urls, "urlpatterns = [", "urlpatterns = [path(\"api/broker/\", broker), ", "api/broker/")
if urls in edits:
    edits[urls] = "from apps.broker_integrations.views import broker\n" + edits[urls]
change(app, 'else if (page.id === "accuracy")',
       'else if (page.id === "broker") content = <Broker />;\n  else if (page.id === "accuracy")',
       "<Broker />")
if app in edits:
    edits[app] = 'import Broker from "./pages/Broker.jsx";\n' + edits[app]

for name, body in FILES.items():
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(body, encoding="utf-8")
(web / "pages/Broker.jsx").write_text(SCREEN, encoding="utf-8")
for path, text in edits.items():
    path.write_text(text, encoding="utf-8")
print("Phase 12 added.")
