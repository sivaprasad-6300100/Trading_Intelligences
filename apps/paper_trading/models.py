from django.db import models


class PaperTrade(models.Model):
    instrument = models.ForeignKey("instruments.Instrument", on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    entry_date = models.DateField()
    entry = models.DecimalField(max_digits=14, decimal_places=4)
    stop = models.DecimalField(max_digits=14, decimal_places=4)
    target = models.DecimalField(max_digits=14, decimal_places=4)
    exit_date = models.DateField(null=True)
    exit_price = models.DecimalField(max_digits=14, decimal_places=4, null=True)
    status = models.CharField(max_length=20, default="Open")
    created_at = models.DateTimeField(auto_now_add=True)
