from django.http import JsonResponse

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
