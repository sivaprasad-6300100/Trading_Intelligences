from apps.broker_integrations.views import broker
from apps.predictions.views import accuracy
from apps.reports.views import dashboard, history
from apps.paper_trading.views import trades as paper_trades
from apps.backtesting.views import backtests
from apps.predictions.views import predictions
from apps.intelligence.views import signals
from apps.indicators.views import indicators
from django.db import connection
from django.http import JsonResponse
from django.urls import path
from django.utils import timezone

from apps.instruments.models import Instrument


def health(request):
    return JsonResponse([{
        "time": timezone.localtime().strftime("%d-%m-%Y %H:%M:%S"),
        "level": "OK",
        "message": f"Django is running. Database: {connection.vendor}.",
    }], safe=False)


def universe(request):
    rows = []
    for stock in Instrument.objects.order_by("symbol"):
        last = stock.prices.order_by("-date").first()
        rows.append({
            "symbol": stock.symbol, "isin": stock.isin, "sector": stock.sector or None,
            "close": float(last.close) if last else None,
            "volume": last.volume if last else None,
        })
    return JsonResponse(rows, safe=False)


urlpatterns = [path("api/broker/", broker), path("api/accuracy/", accuracy), path("api/dashboard/", dashboard), path("api/history/", history), path("api/paper/", paper_trades), path("api/backtests/", backtests), path("api/predictions/", predictions), path("api/signals/", signals), path("api/indicators/", indicators), path("api/health/", health), path("api/universe/", universe)]
