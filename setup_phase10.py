"""Phase 10: price charts and dashboard. Run once from the backend folder."""
from pathlib import Path

BACK = Path(__file__).resolve().parent
FRONT = BACK.parent / "frontend" / "src"

VIEWS = '''from django.http import JsonResponse

from apps.indicators.calc import JUMP, sma
from apps.instruments.models import Instrument
from apps.market_data.models import DailyPrice

SHOW = 120  # trading days on the chart


def dashboard(request):
    dates = DailyPrice.objects.values_list("date", flat=True).distinct().order_by("date")
    days = list(dates)
    return JsonResponse({"stocks": Instrument.objects.count(), "days": len(days),
                         "latest": days[-1] if days else None})


def history(request):
    symbol = request.GET.get("symbol", "").strip().upper()
    stock = Instrument.objects.filter(symbol=symbol).first()
    rows, closes, note = [], [], ""
    for p in stock.prices.order_by("date") if stock else []:
        close = float(p.close)
        if closes and abs(close / closes[-1] - 1) > JUMP:
            closes, note = [], "Big price jump (possible split or bonus): averages restart there."
        closes.append(close)
        rows.append({"date": p.date, "open": float(p.open), "high": float(p.high),
                     "low": float(p.low), "close": close, "volume": p.volume,
                     "sma20": sma(closes, 20), "sma50": sma(closes, 50)})
    if not rows:
        return JsonResponse({"error": f"No prices for {symbol or 'that symbol'}."}, status=404)
    return JsonResponse({"symbol": symbol, "note": note, "rows": rows[-SHOW:]})
'''

TESTS = '''from datetime import date, timedelta

from django.test import TestCase

from apps.instruments.models import Instrument
from apps.market_data.models import DailyPrice


class ChartTests(TestCase):
    def test_history_and_dashboard(self):
        stock = Instrument.objects.create(isin="INE000000001", symbol="TEST")
        for i in range(25):
            DailyPrice.objects.create(instrument=stock, date=date(2026, 1, 1) + timedelta(i),
                                      open=100, high=101, low=99, close=100, volume=5, source="test")
        rows = self.client.get("/api/history/?symbol=test").json()["rows"]
        self.assertEqual((len(rows), rows[18]["sma20"], rows[19]["sma20"]), (25, None, 100))
        self.assertEqual(self.client.get("/api/dashboard/").json()["days"], 25)
        self.assertEqual(self.client.get("/api/history/?symbol=NONE").status_code, 404)
'''

ANALYSIS = '''import { useState } from "react";
import CandleChart from "../components/CandleChart.jsx";
import DataTable from "../components/DataTable.jsx";

export default function Analysis() {
  const [symbol, setSymbol] = useState("");
  const [data, setData] = useState(null);
  const [message, setMessage] = useState("Type a symbol, for example RELIANCE.");

  const show = () => {
    setMessage("Loading...");
    fetch(`/api/history/?symbol=${encodeURIComponent(symbol)}`)
      .then((r) => r.json())
      .then((d) => {
        setData(d.error ? null : d);
        setMessage(d.error ?? d.note);
      })
      .catch(() => { setData(null); setMessage("Couldn't load data. Start the Django server."); });
  };

  const rows = (data?.rows ?? []).slice(-20).reverse().map((r) => ({
    Date: r.date, Open: r.open, High: r.high, Low: r.low, Close: r.close, Volume: r.volume,
  }));

  return (
    <>
      <p>
        <label>Symbol <input value={symbol} onChange={(e) => setSymbol(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && show()} /></label>{" "}
        <button onClick={show}>Show chart</button>
      </p>
      <p role="status">{message}</p>
      {data && <CandleChart symbol={data.symbol} rows={data.rows} />}
      {data && <DataTable columns={["Date", "Open", "High", "Low", "Close", "Volume"]} rows={rows} />}
    </>
  );
}
'''

CHART = '''const W = 800;
const PRICE = 300;
const VOL = 70;
const LEFT = 60;

export default function CandleChart({ symbol, rows }) {
  const high = Math.max(...rows.map((r) => r.high));
  const low = Math.min(...rows.map((r) => r.low));
  const maxVol = Math.max(...rows.map((r) => r.volume)) || 1;
  const step = (W - LEFT) / Math.max(rows.length, 30);
  const x = (i) => LEFT + i * step + step / 2;
  const y = (v) => 10 + ((high - v) / (high - low || 1)) * (PRICE - 20);
  const line = (key) => rows.map((r, i) => (r[key] === null ? "" : `${x(i)},${y(r[key])}`)).join(" ");

  return (
    <figure style={{ margin: "0 0 16px" }}>
      <svg viewBox={`0 0 ${W} ${PRICE + VOL}`} width="100%" role="img" aria-label={`${symbol} daily prices`}>
        {[high, (high + low) / 2, low].map((v, i) => (
          <g key={i}>
            <line x1={LEFT} x2={W} y1={y(v)} y2={y(v)} stroke="var(--line)" />
            <text x="0" y={y(v) + 4} fontSize="12" fill="currentColor">{v.toFixed(1)}</text>
          </g>
        ))}
        {rows.map((r, i) => {
          const up = r.close >= r.open;
          const color = up ? "#1a9e6c" : "#d64550";
          const height = (r.volume / maxVol) * VOL;
          return (
            <g key={r.date}>
              <title>{`${r.date}  O ${r.open}  H ${r.high}  L ${r.low}  C ${r.close}  Vol ${r.volume}`}</title>
              <line x1={x(i)} x2={x(i)} y1={y(r.high)} y2={y(r.low)} stroke={color} />
              <rect x={x(i) - step * 0.35} width={step * 0.7} y={y(Math.max(r.open, r.close))}
                height={Math.max(1, Math.abs(y(r.open) - y(r.close)))} stroke={color} fill={up ? "var(--bg)" : color} />
              <rect x={x(i) - step * 0.35} width={step * 0.7} y={PRICE + VOL - height} height={height} fill={color} opacity="0.5" />
            </g>
          );
        })}
        <polyline points={line("sma20")} fill="none" stroke="#2f7fd1" strokeWidth="1.5" />
        <polyline points={line("sma50")} fill="none" stroke="#d08a1e" strokeWidth="1.5" />
      </svg>
      <figcaption>
        {rows[0].date} to {rows[rows.length - 1].date}. Blue line: SMA 20. Orange line: SMA 50. Bars below: volume.
      </figcaption>
    </figure>
  );
}
'''

OVERVIEW = '''import { useEffect, useState } from "react";
import DataTable from "../components/DataTable.jsx";
import { getJson } from "../services/api.js";

export default function Overview() {
  const [info, setInfo] = useState(null);
  const [signals, setSignals] = useState(null);
  const [paper, setPaper] = useState(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    const fail = () => setMessage("Some data didn't load. Check the Django server, then reload.");
    getJson("dashboard/").then(setInfo).catch(fail);
    getJson("signals/").then(setSignals).catch(fail);
    getJson("paper/").then(setPaper).catch(fail);
  }, []);

  const count = (name) => (signals ? signals.filter((s) => s.signal === name).length : "...");
  const rows = (signals ?? [])
    .filter((s) => s.signal === "Bullish" || s.signal === "Bearish")
    .slice(0, 15)
    .map((s) => ({ Symbol: s.symbol, Signal: s.signal, Close: s.close, Reason: s.reason }));

  return (
    <>
      <p role="status">{message}</p>
      {info && <p>{info.stocks} stocks, {info.days} trading days loaded, latest {info.latest ?? "none"}.
        {info.days < 50 && " Signals need at least 50 days."}</p>}
      <DataTable columns={["Bullish", "Bearish", "Sideways", "No Trade"]} rows={[{
        Bullish: count("Bullish"), Bearish: count("Bearish"),
        Sideways: count("Sideways"), "No Trade": count("No Trade") }]} />
      {paper && <p>Paper trading: {paper.trades.filter((t) => t.open).length} open trades, virtual cash ₹{paper.cash}.</p>}
      <h2>Bullish and Bearish stocks</h2>
      <DataTable columns={["Symbol", "Signal", "Close", "Reason"]} rows={rows}
        empty={signals ? "None right now." : "Loading..."} />
    </>
  );
}
'''

app = FRONT / "App.jsx"
urls = BACK / "config/urls.py"
# Check both files before writing anything.
text = app.read_text(encoding="utf-8")
url_text = urls.read_text(encoding="utf-8")
anchor = "else if (live[page.id])"
if anchor not in text or "urlpatterns = [" not in url_text:
    raise SystemExit("Stopped, nothing changed: App.jsx or urls.py looks different. Send them to me.")

if "pages/Analysis.jsx" not in text:
    text = 'import Analysis from "./pages/Analysis.jsx";\n' + text.replace(
        anchor, 'else if (page.id === "analysis") content = <Analysis />;\n  ' + anchor, 1)
if "apps.reports.views" not in url_text:
    url_text = "from apps.reports.views import dashboard, history\n" + url_text.replace(
        "urlpatterns = [",
        'urlpatterns = [path("api/dashboard/", dashboard), path("api/history/", history), ', 1)

files = {BACK / "apps/reports/views.py": VIEWS, BACK / "apps/reports/tests.py": TESTS,
         FRONT / "pages/Analysis.jsx": ANALYSIS, FRONT / "pages/Overview.jsx": OVERVIEW,
         FRONT / "components/CandleChart.jsx": CHART, app: text, urls: url_text}
for path, body in files.items():
    path.write_text(body, encoding="utf-8")
print("Phase 10 files created.")
