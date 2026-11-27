from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class DoctorAvailability(models.Model):
    class Weekday(models.IntegerChoices):
        MONDAY = 0
        TUESDAY = 1
        WEDNESDAY = 2
        THURSDAY = 3
        FRIDAY = 4
        SATURDAY = 5
        SUNDAY = 6

    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="availabilities")
    weekday = models.IntegerField(choices=Weekday.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_minutes = models.PositiveSmallIntegerField(default=30)

    class Meta:
        ordering = ["doctor", "weekday", "start_time"]
        verbose_name_plural = "doctor availabilities"
        constraints = [
            models.CheckConstraint(
                condition=Q(start_time__lt=models.F("end_time")),
                name="availability_start_before_end",
            ),
        ]

    def __str__(self):
        return f"{self.doctor} · {self.get_weekday_display()} {self.start_time:%H:%M}–{self.end_time:%H:%M}"


class Appointment(models.Model):
    class Status(models.TextChoices):
        BOOKED = "booked", "Booked"
        CHECKED_IN = "checked_in", "Checked in"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class Type(models.TextChoices):
        CONSULTATION = "consultation", "Consultation"
        FOLLOW_UP = "follow_up", "Follow-up"
        CHECK_UP = "check_up", "Check-up"

    TRANSITIONS = {
        Status.BOOKED: {Status.CHECKED_IN, Status.CANCELLED},
        Status.CHECKED_IN: {Status.COMPLETED, Status.CANCELLED},
        Status.COMPLETED: set(),
        Status.CANCELLED: set(),
    }
    ACTIVE_STATUSES = (Status.BOOKED, Status.CHECKED_IN)

    patient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="appointments_as_patient"
    )
    doctor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="appointments_as_doctor"
    )
    start = models.DateTimeField()
    end = models.DateTimeField()
    appointment_type = models.CharField(max_length=20, choices=Type.choices, default=Type.CONSULTATION)
    reason = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.BOOKED)

    booked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    checked_in_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start"]
        indexes = [
            models.Index(fields=["doctor", "start"]),
            models.Index(fields=["patient", "status"]),
            models.Index(fields=["status", "start"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["doctor", "start"],
                condition=~Q(status="cancelled"),
                name="unique_active_doctor_slot",
            ),
            models.CheckConstraint(condition=Q(start__lt=models.F("end")), name="appointment_start_before_end"),
        ]

    def __str__(self):
        local = timezone.localtime(self.start)
        return f"{self.patient} with {self.doctor} on {local:%d %b %Y, %H:%M}"

    def can_transition(self, new_status):
        return new_status in self.TRANSITIONS[self.status]

    @property
    def is_active(self):
        return self.status in self.ACTIVE_STATUSES

    @property
    def is_upcoming(self):
        return self.is_active and self.start >= timezone.now()
