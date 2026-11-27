from django.db import models


class Medicine(models.Model):
    name = models.CharField(max_length=120, unique=True)
    form = models.CharField(max_length=30, default="Tablet")
    strength = models.CharField(max_length=30, blank=True)
    unit_price = models.DecimalField(max_digits=8, decimal_places=2)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} {self.strength}".strip()


class Prescription(models.Model):
    appointment = models.OneToOneField(
        "appointments.Appointment", on_delete=models.CASCADE, related_name="prescription"
    )
    diagnosis = models.CharField(max_length=255)
    advice = models.TextField(blank=True)
    follow_up_in_days = models.PositiveSmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Rx #{self.pk} · {self.appointment.patient}"

    @property
    def doctor(self):
        return self.appointment.doctor

    @property
    def patient(self):
        return self.appointment.patient


class PrescriptionItem(models.Model):
    class Frequency(models.TextChoices):
        OD = "1-0-0", "Once daily (morning)"
        HS = "0-0-1", "Once daily (night)"
        BD = "1-0-1", "Twice daily"
        TDS = "1-1-1", "Three times daily"
        SOS = "SOS", "As needed"

    prescription = models.ForeignKey(Prescription, on_delete=models.CASCADE, related_name="items")
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT, related_name="+")
    frequency = models.CharField(max_length=10, choices=Frequency.choices, default=Frequency.BD)
    duration_days = models.PositiveSmallIntegerField(default=5)
    quantity = models.PositiveSmallIntegerField(default=10)
    instructions = models.CharField(max_length=120, blank=True)
    unit_price = models.DecimalField(max_digits=8, decimal_places=2, editable=False)

    def __str__(self):
        return f"{self.medicine} × {self.quantity}"

    def save(self, *args, **kwargs):
        if self.unit_price is None:
            self.unit_price = self.medicine.unit_price
        super().save(*args, **kwargs)

    @property
    def line_total(self):
        return self.unit_price * self.quantity
