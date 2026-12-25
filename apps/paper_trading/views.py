import json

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
