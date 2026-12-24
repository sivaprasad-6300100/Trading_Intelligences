from django.db import models


class DailyPrice(models.Model):
    instrument = models.ForeignKey("instruments.Instrument", on_delete=models.CASCADE, related_name="prices")
    date = models.DateField()
    open = models.DecimalField(max_digits=14, decimal_places=4)
    high = models.DecimalField(max_digits=14, decimal_places=4)
    low = models.DecimalField(max_digits=14, decimal_places=4)
    close = models.DecimalField(max_digits=14, decimal_places=4)
    prev_close = models.DecimalField(max_digits=14, decimal_places=4, null=True)
    volume = models.BigIntegerField()
    source = models.CharField(max_length=200)
    imported_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["instrument", "date"], name="one_price_per_day")]
