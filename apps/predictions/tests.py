from django.test import SimpleTestCase

from .accuracy import report, samples


class AccuracyTests(SimpleTestCase):
    def test_no_result_without_history(self):
        rows = [(i, 101, 99, 100) for i in range(40)]
        self.assertEqual(list(samples(rows)), [])

    def test_compares_with_all_stocks(self):
        found = [(1, "Bullish", 2.0), (1, "No Trade", -1.0)]
        row = report(found)[0]
        self.assertEqual((row["right"], row["normal"], row["verdict"]),
                         (100, 50, "Too few to judge"))
