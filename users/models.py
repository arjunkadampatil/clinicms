from datetime import date

from django.contrib.auth.models import AbstractUser, Group
from django.db import models


class Role(models.TextChoices):
    ADMIN = "admin", "Admin"
    DOCTOR = "doctor", "Doctor"
    RECEPTIONIST = "receptionist", "Receptionist"
    PATIENT = "patient", "Patient"


STAFF_ROLES = (Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST)


class User(AbstractUser):
    class Gender(models.TextChoices):
        MALE = "M", "Male"
        FEMALE = "F", "Female"
        OTHER = "O", "Other"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.PATIENT)
    phone = models.CharField(max_length=15, blank=True)

    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=1, choices=Gender.choices, blank=True)
    blood_group = models.CharField(max_length=3, blank=True)
    address = models.CharField(max_length=255, blank=True)

    specialization = models.CharField(max_length=100, blank=True)
    consultation_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0)

    class Meta:
        ordering = ["first_name", "last_name"]

    def __str__(self):
        return self.display_name

    @property
    def display_name(self):
        name = self.get_full_name() or self.username
        return f"Dr. {name}" if self.role == Role.DOCTOR else name

    @property
    def age(self):
        if not self.date_of_birth:
            return None
        today = date.today()
        dob = self.date_of_birth
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    @property
    def initials(self):
        parts = [p for p in (self.first_name, self.last_name) if p]
        return "".join(p[0] for p in parts).upper() or self.username[:2].upper()

    def save(self, *args, **kwargs):
        if self.role == Role.ADMIN:
            self.is_staff = True
        super().save(*args, **kwargs)
        self.sync_role_group()

    def sync_role_group(self):
        role_groups = Group.objects.filter(name__in=Role.values)
        current = set(self.groups.filter(name__in=Role.values).values_list("name", flat=True))
        if current == {self.role}:
            return
        self.groups.remove(*role_groups.exclude(name=self.role))
        group, _ = Group.objects.get_or_create(name=self.role)
        self.groups.add(group)
