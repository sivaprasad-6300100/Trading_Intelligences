from django.db import models


class Prediction(models.Model):
    instrument = models.ForeignKey("instruments.Instrument", on_delete=models.CASCADE)
    date = models.DateField()
    signal = models.CharField(max_length=10)
    reason = models.CharField(max_length=200)
    close = models.DecimalField(max_digits=14, decimal_places=4)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["instrument", "date"], name="one_prediction_per_day")]
