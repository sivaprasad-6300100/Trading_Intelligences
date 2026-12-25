"""Phase 9: stop-loss, position size and paper (virtual) trading.
Run once from the backend folder. It places no real orders."""
from pathlib import Path

BACK = Path(__file__).resolve().parent
FRONT = BACK.parent / "frontend" / "src"

FILES = {}

FILES["apps/risk_management/risk.py"] = '''"""Position sizing for buy (long) trades only."""
import os

CAPITAL = float(os.getenv("PAPER_CAPITAL", "100000"))
RISK_PERCENT = float(os.getenv("PAPER_RISK_PERCENT", "1"))
MAX_STOCK_PERCENT = 20  # most money in one stock
ATR_MULTIPLE = 2
REWARD = 2  # target is this many times the risk


def plan(entry, atr=None, stop=None, cash=CAPITAL):
    if stop is None:
        if not atr:
            raise ValueError("Not enough data for ATR. Type a stop-loss price.")
        stop = entry - ATR_MULTIPLE * atr
    if not 0 < stop < entry:
        raise ValueError(f"Stop-loss must be above 0 and below {entry}.")
    per_share = entry - stop
    qty = int(min(CAPITAL * RISK_PERCENT / 100 / per_share,
                  CAPITAL * MAX_STOCK_PERCENT / 100 / entry,
                  max(cash, 0) / entry))
    if qty < 1:
        raise ValueError("Quantity is 0: too expensive for your risk limit or cash.")
    return {"entry": round(entry, 2), "stop": round(stop, 2),
            "target": round(entry + REWARD * per_share, 2), "quantity": qty,
            "cost": round(qty * entry, 2), "max_loss": round(qty * per_share, 2)}
'''

FILES["apps/paper_trading/__init__.py"] = ""
FILES["apps/paper_trading/migrations/__init__.py"] = ""
FILES["apps/paper_trading/apps.py"] = '''from django.apps import AppConfig


class PaperTradingConfig(AppConfig):
    name = "apps.paper_trading"
    default_auto_field = "django.db.models.BigAutoField"
'''

FILES["apps/paper_trading/models.py"] = '''from django.db import models


class PaperTrade(models.Model):
    instrument = models.ForeignKey("instruments.Instrument", on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    entry_date = models.DateField()
    entry = models.DecimalField(max_digits=14, decimal_places=4)
    stop = models.DecimalField(max_digits=14, decimal_places=4)
    target = models.DecimalField(max_digits=14, decimal_places=4)
    exit_date = models.DateField(null=True)
    exit_price = models.DecimalField(max_digits=14, decimal_places=4, null=True)
    status = models.CharField(max_length=20, default="Open")
    created_at = models.DateTimeField(auto_now_add=True)
'''

FILES["apps/paper_trading/engine.py"] = '''from apps.indicators.calc import JUMP

COST = 0.0025  # assumed round-trip cost, not your actual charges


def check_exit(trade):
    """Close an open trade if a later day hit its stop or target."""
    previous = float(trade.entry)
    for day in trade.instrument.prices.filter(date__gt=trade.entry_date).order_by("date"):
        o, h, l, c = (float(x) for x in (day.open, day.high, day.low, day.close))
        if abs(c / previous - 1) > JUMP:
            return "Check for split"  # left open for you to check
        previous = c
        stop, target = float(trade.stop), float(trade.target)
        # If both were hit on one day, assume the stop came first.
        if o <= stop or l <= stop:
            close(trade, day.date, min(o, stop), "Stop-loss hit")
        elif o >= target or h >= target:
            close(trade, day.date, max(o, target), "Target hit")
        else:
            continue
        break
    return trade.status


def close(trade, date, price, status):
    trade.exit_date, trade.exit_price, trade.status = date, round(price, 4), status
    trade.save()


def profit(trade, price):
    entry = float(trade.entry)
    return round(trade.quantity * (price - entry - entry * COST), 2)
'''

FILES["apps/paper_trading/views.py"] = '''import json

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from apps.indicators.calc import summarise
from apps.instruments.models import Instrument
from apps.risk_management import risk

from .engine import check_exit, close, profit
from .models import PaperTrade


def error(message):
    return JsonResponse({"error": message}, status=400)


def cash_left():
    cash = risk.CAPITAL
    for t in PaperTrade.objects.all():
        if t.exit_price is None:
            cash -= float(t.entry) * t.quantity
        else:
            cash += profit(t, float(t.exit_price))
    return round(cash, 2)


@csrf_exempt
def trades(request):
    if request.method == "POST":
        # JSON only, so other websites cannot post a plain form here.
        if request.content_type != "application/json":
            return error("Send JSON.")
        try:
            return post(json.loads(request.body))
        except (ValueError, TypeError, KeyError) as e:
            return error(str(e))
    rows = []
    for t in PaperTrade.objects.select_related("instrument").order_by("-id"):
        note = check_exit(t) if t.exit_price is None else t.status
        last = t.instrument.prices.order_by("-date").first()
        price = float(t.exit_price if t.exit_price is not None else last.close)
        rows.append({
            "id": t.id, "symbol": t.instrument.symbol, "quantity": t.quantity,
            "date": t.entry_date, "entry": float(t.entry), "stop": float(t.stop),
            "target": float(t.target),
            "exit": None if t.exit_price is None else float(t.exit_price),
            "pnl": profit(t, price), "status": note, "open": t.exit_price is None,
        })
    return JsonResponse({"cash": cash_left(), "capital": risk.CAPITAL, "trades": rows})


def post(data):
    if data["action"] == "close":
        t = PaperTrade.objects.filter(id=data["id"], exit_price=None).first()
        if not t:
            return error("That trade is not open.")
        check_exit(t)
        if t.exit_price is None:
            last = t.instrument.prices.order_by("-date").first()
            close(t, last.date, float(last.close), "Closed by you")
        return JsonResponse({"message": f"{t.instrument.symbol}: {t.status}"})

    symbol = str(data["symbol"]).strip().upper()
    stock = Instrument.objects.filter(symbol=symbol).first()
    history = list(stock.prices.order_by("date")) if stock else []
    if not history:
        return error(f"No prices for {symbol or 'that symbol'}.")
    values = summarise([(float(p.high), float(p.low), float(p.close)) for p in history])
    stop = data.get("stop")
    result = risk.plan(values["close"], values["atr"],
                       None if stop in (None, "") else float(stop), cash_left())
    result.update(symbol=symbol, date=history[-1].date)
    if data["action"] == "buy":
        if PaperTrade.objects.filter(instrument=stock, exit_price=None).exists():
            return error(f"You already have an open trade in {symbol}.")
        PaperTrade.objects.create(
            instrument=stock, quantity=result["quantity"], entry_date=history[-1].date,
            entry=result["entry"], stop=result["stop"], target=result["target"])
    return JsonResponse(result)
'''

FILES["apps/paper_trading/tests.py"] = '''import json
from datetime import date

from django.test import TestCase

from apps.instruments.models import Instrument
from apps.market_data.models import DailyPrice


class PaperTradeTests(TestCase):
    def setUp(self):
        self.stock = Instrument.objects.create(isin="INE000000001", symbol="TEST")
        self.add(1, 100, 101, 99, 100)

    def add(self, day, o, h, l, c):
        DailyPrice.objects.create(instrument=self.stock, date=date(2026, 1, day), open=o,
                                  high=h, low=l, close=c, volume=1, source="test")

    def post(self, **data):
        return self.client.post("/api/paper/", json.dumps(data), content_type="application/json")

    def first(self):
        return self.client.get("/api/paper/").json()["trades"][0]

    def test_size_and_stop(self):
        r = self.post(action="buy", symbol="test", stop=90).json()
        self.assertEqual((r["quantity"], r["target"]), (100, 120))
        self.add(2, 95, 96, 89, 92)
        t = self.first()
        self.assertEqual((t["status"], t["exit"]), ("Stop-loss hit", 90))
        self.assertEqual(t["pnl"], -1025)

    def test_gap_above_target(self):
        self.post(action="buy", symbol="TEST", stop=90)
        self.add(2, 125, 126, 124, 125)
        self.assertEqual(self.first()["exit"], 125)

    def test_bad_requests(self):
        self.assertEqual(self.post(action="buy", symbol="TEST").status_code, 400)
        self.assertEqual(self.post(action="buy", symbol="TEST", stop=110).status_code, 400)
        self.post(action="buy", symbol="TEST", stop=90)
        self.assertEqual(self.post(action="buy", symbol="TEST", stop=90).status_code, 400)
'''

JSX = {}
JSX["services/paper.js"] = '''export async function sendPaper(body) {
  const response = await fetch("/api/paper/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}
'''

JSX["pages/Risk.jsx"] = '''import { useState } from "react";
import DataTable from "../components/DataTable.jsx";
import { sendPaper } from "../services/paper.js";

export default function Risk() {
  const [symbol, setSymbol] = useState("");
  const [stop, setStop] = useState("");
  const [plan, setPlan] = useState(null);
  const [message, setMessage] = useState("");

  const run = (action) =>
    sendPaper({ action, symbol, stop })
      .then((p) => {
        setPlan(p);
        setMessage(action === "buy" ? `Bought ${p.quantity} ${p.symbol} on paper.` : "");
      })
      .catch((e) => setMessage(e.message));

  const edit = (set) => (e) => {
    set(e.target.value);
    setPlan(null);
    setMessage("");
  };

  return (
    <>
      <p>
        <label>Symbol <input value={symbol} onChange={edit(setSymbol)} /></label>{" "}
        <label>Stop-loss <input type="number" value={stop} onChange={edit(setStop)} placeholder="Auto (2 x ATR)" /></label>{" "}
        <button onClick={() => run("plan")}>Check size</button>{" "}
        {plan && <button onClick={() => run("buy")}>Buy on paper</button>}
      </p>
      <p role="status">{message}</p>
      <DataTable
        columns={["Symbol", "Date", "Entry", "Stop-loss", "Target", "Quantity", "Cost", "Planned loss"]}
        rows={plan ? [{ Symbol: plan.symbol, Date: plan.date, Entry: plan.entry, "Stop-loss": plan.stop,
          Target: plan.target, Quantity: plan.quantity, Cost: plan.cost, "Planned loss": plan.max_loss }] : []}
        empty="Type a symbol and check the size."
      />
    </>
  );
}
'''

JSX["pages/Paper.jsx"] = '''import { useCallback, useEffect, useState } from "react";
import DataTable from "../components/DataTable.jsx";
import { getJson } from "../services/api.js";
import { sendPaper } from "../services/paper.js";

export default function Paper() {
  const [data, setData] = useState(null);
  const [message, setMessage] = useState("");

  const load = useCallback(() => {
    getJson("paper/").then(setData).catch(() => setMessage("Couldn't load trades. Start the Django server."));
  }, []);
  useEffect(load, [load]);

  const closeTrade = (id) =>
    sendPaper({ action: "close", id })
      .then((r) => { setMessage(r.message); load(); })
      .catch((e) => setMessage(e.message));

  const rows = (data?.trades ?? []).map((t) => ({
    Symbol: t.symbol, Quantity: t.quantity, Bought: t.date, Entry: t.entry, "Stop-loss": t.stop,
    Target: t.target, Exit: t.exit ?? "-", "Profit or loss": t.pnl, Status: t.status,
    Action: t.open ? <button onClick={() => closeTrade(t.id)}>Close</button> : "-",
  }));

  return (
    <>
      {data && <p>Virtual cash: ₹{data.cash} of ₹{data.capital}</p>}
      <p role="status">{message}</p>
      <DataTable
        columns={["Symbol", "Quantity", "Bought", "Entry", "Stop-loss", "Target", "Exit", "Profit or loss", "Status", "Action"]}
        rows={rows}
        empty="No virtual trades yet. Buy one from Risk analysis."
      />
    </>
  );
}
'''


def patch(path, anchor, new, marker):
    """Add `new` in front of `anchor`, keeping everything already in the file."""
    text = path.read_text(encoding="utf-8")
    if marker in text:
        return path, text
    if anchor not in text:
        raise SystemExit(f"Stopped, nothing changed: '{anchor}' not found in {path}")
    return path, text.replace(anchor, new + anchor, 1)


app = FRONT / "App.jsx"
if not app.exists():
    raise SystemExit(f"Stopped, nothing changed: {app} not found")

# Work out every edit first, so a failure leaves your files untouched.
text = app.read_text(encoding="utf-8")
if "pages/Paper.jsx" not in text:
    anchor = "else if (live[page.id])"
    if anchor not in text:
        raise SystemExit("Stopped, nothing changed: App.jsx looks different. Send it to me.")
    text = ('import Paper from "./pages/Paper.jsx";\nimport Risk from "./pages/Risk.jsx";\n'
            + text.replace(anchor, 'else if (page.id === "risk") content = <Risk />;\n'
                           '  else if (page.id === "paper") content = <Paper />;\n  ' + anchor, 1))

urls = BACK / "config/urls.py"
url_text = urls.read_text(encoding="utf-8")
if "paper_trading" not in url_text:
    if "urlpatterns = [" not in url_text:
        raise SystemExit("Stopped, nothing changed: config/urls.py looks different.")
    url_text = ("from apps.paper_trading.views import trades as paper_trades\n" + url_text.replace(
        "urlpatterns = [", 'urlpatterns = [path("api/paper/", paper_trades), ', 1))

settings_path, settings = patch(BACK / "config/settings.py", '"apps.predictions",',
                                '"apps.paper_trading",\n    ', "apps.paper_trading")

for name, body in FILES.items():
    target = BACK / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding="utf-8")
for name, body in JSX.items():
    (FRONT / name).write_text(body, encoding="utf-8")
app.write_text(text, encoding="utf-8")
urls.write_text(url_text, encoding="utf-8")
settings_path.write_text(settings, encoding="utf-8")
print("Phase 9 files created.")
