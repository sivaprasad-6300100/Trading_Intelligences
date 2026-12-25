from unittest.mock import patch

from django.test import TestCase

from apps.instruments.models import Instrument

from .dhan import DhanError, call
from .management.commands.dhan_download import save


class DhanTests(TestCase):
    def test_orders_are_blocked(self):
        with self.assertRaises(DhanError):
            call("orders", {"quantity": 1})

    def test_save_skips_duplicates_and_bad_rows(self):
        stock = Instrument.objects.create(isin="INE000000001", symbol="TEST")
        data = {"timestamp": [1767205800, 1767292200], "open": [10, 10], "high": [11, 5],
                "low": [9, 9], "close": [10, 10], "volume": [1, 1]}
        self.assertEqual((save(stock, data), save(stock, data)), (1, 0))
        self.assertEqual(str(stock.prices.get().date), "2026-01-01")

    def test_screen_data(self):
        answers = {"profile": {"dataPlan": "Deactive"}, "fundlimit": {"availabelBalance": 5},
                   "holdings": []}
        with patch("apps.broker_integrations.views.call", side_effect=answers.get):
            data = self.client.get("/api/broker/").json()
        self.assertEqual((data["connected"], data["cash"]), (True, 5))
