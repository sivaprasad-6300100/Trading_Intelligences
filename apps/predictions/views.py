import json
from django.conf import settings
from django.db.models import Case, IntegerField, Value, When
from django.http import JsonResponse

from apps.indicators.calc import JUMP
from apps.market_data.models import DailyPrice

from .models import Prediction

AFTER = 5  # trading days


def outcome(p, later):
    """later: closes of the stored days after the prediction, oldest first."""
    if len(later) < AFTER:
        return None, f"Waiting: {len(later)} of {AFTER} days"
    path = [float(p.close)] + later[:AFTER]
    if any(abs(b / a - 1) > JUMP for a, b in zip(path, path[1:])):
        return None, "Not comparable: big price jump"
    change = round((path[-1] / path[0] - 1) * 100, 2)
    if p.signal == "Bullish":
        return change, "Right" if change > 0 else "Wrong"
    if p.signal == "Bearish":
        return change, "Right" if change < 0 else "Wrong"
    return change, "Not scored"


def predictions(request):
    order = Case(When(signal="Bullish", then=Value(0)), When(signal="Bearish", then=Value(1)),
                 When(signal="Sideways", then=Value(2)), default=Value(3), output_field=IntegerField())
    saved = list(Prediction.objects.select_related("instrument")
                 .order_by("-date", order, "instrument__symbol")[:3000])
    closes = {}
    if saved:
        rows = DailyPrice.objects.filter(
            instrument_id__in={p.instrument_id for p in saved},
            date__gt=min(p.date for p in saved),
        ).order_by("date").values_list("instrument_id", "date", "close")
        for stock_id, day, close in rows.iterator():
            closes.setdefault(stock_id, []).append((day, float(close)))
    result = []
    for p in saved:
        change, verdict = outcome(p, [c for d, c in closes.get(p.instrument_id, []) if d > p.date])
        result.append({"date": p.date.strftime("%d-%m-%Y"), "symbol": p.instrument.symbol,
                       "signal": p.signal, "close": float(p.close), "change": change, "result": verdict})
    return JsonResponse(result, safe=False)


def accuracy(request):
    path = settings.BASE_DIR / "accuracy_result.json"
    return JsonResponse(json.loads(path.read_text()) if path.exists() else [], safe=False)
