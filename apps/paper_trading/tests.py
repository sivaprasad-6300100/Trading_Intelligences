import json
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
