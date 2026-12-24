from django.db import models


class Instrument(models.Model):
    isin = models.CharField(max_length=12, unique=True)
    symbol = models.CharField(max_length=30, db_index=True)
    exchange = models.CharField(max_length=10, default="NSE")
    name = models.CharField(max_length=200, blank=True)
    series = models.CharField(max_length=10, blank=True)
    sector = models.CharField(max_length=100, blank=True)
    security_type = models.CharField(max_length=20, default="UNVERIFIED")

    def __str__(self):
        return self.symbol
