from datetime import date, timedelta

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
