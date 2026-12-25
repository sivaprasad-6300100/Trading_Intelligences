from itertools import groupby

from django.http import JsonResponse

from apps.indicators.calc import summarise
from apps.market_data.models import DailyPrice

from .signals import classify

ORDER = {"Bullish": 0, "Bearish": 1, "Sideways": 2, "No Trade": 3}


def signals(request):
    prices = DailyPrice.objects.order_by("instrument__symbol", "instrument_id", "date").values_list(
        "instrument_id", "instrument__symbol", "date", "high", "low", "close")
    latest = DailyPrice.objects.order_by("-date").values_list("date", flat=True).first()
    result = []
    for (_, symbol), group in groupby(prices.iterator(), key=lambda r: (r[0], r[1])):
        group = list(group)
        values = summarise([(float(r[3]), float(r[4]), float(r[5])) for r in group])
        day = group[-1][2]
        if day < latest:
            label, reason = "No Trade", "No price on the latest day"
        else:
            label, reason = classify(values)
        result.append({"symbol": symbol, "date": day.strftime("%d-%m-%Y"),
                       "close": values["close"], "signal": label, "reason": reason})
    result.sort(key=lambda r: (ORDER[r["signal"]], r["symbol"]))
    return JsonResponse(result, safe=False)
