import json

from django.conf import settings
from django.http import JsonResponse


def backtests(request):
    path = settings.BASE_DIR / "backtest_result.json"
    return JsonResponse(json.loads(path.read_text()) if path.exists() else [], safe=False)
