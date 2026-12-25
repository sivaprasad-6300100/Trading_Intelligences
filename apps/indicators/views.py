from itertools import groupby

from django.http import JsonResponse

from apps.market_data.models import DailyPrice

from .calc import summarise


def indicators(request):
    prices = DailyPrice.objects.order_by("instrument__symbol", "instrument_id", "date").values_list(
        "instrument_id", "instrument__symbol", "high", "low", "close")
    result = []
    for (_, symbol), group in groupby(prices.iterator(), key=lambda r: (r[0], r[1])):
        rows = [(float(h), float(l), float(c)) for _, _, h, l, c in group]
        result.append({"symbol": symbol, **summarise(rows)})
    return JsonResponse(result, safe=False)
