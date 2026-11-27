from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from appointments.models import Appointment, DoctorAvailability
from appointments.services import book_appointment
from prescriptions.models import Medicine
from users.models import Role, User

PASSWORD = "Str0ng!pass"


def make_user(username, role, **extra):
    user = User(username=username, role=role, email=f"{username}@example.com", **extra)
    user.set_password(PASSWORD)
    user.save()
    return user


@pytest.fixture
def admin_user(db):
    return make_user("admin1", Role.ADMIN, first_name="Ada", last_name="Admin")


@pytest.fixture
def receptionist(db):
    return make_user("desk1", Role.RECEPTIONIST, first_name="Riya", last_name="Desk")


@pytest.fixture
def doctor(db):
    doc = make_user(
        "doc1",
        Role.DOCTOR,
        first_name="Asha",
        last_name="Rao",
        specialization="General Physician",
        consultation_fee=Decimal("500"),
    )
    for weekday in range(7):
        DoctorAvailability.objects.create(
            doctor=doc, weekday=weekday, start_time=time(9, 0), end_time=time(12, 0), slot_minutes=30
        )
    return doc


@pytest.fixture
def other_doctor(db):
    doc = make_user("doc2", Role.DOCTOR, first_name="Kiran", last_name="Das", consultation_fee=Decimal("800"))
    for weekday in range(7):
        DoctorAvailability.objects.create(doctor=doc, weekday=weekday, start_time=time(9, 0), end_time=time(12, 0))
    return doc


@pytest.fixture
def patient(db):
    return make_user("pat1", Role.PATIENT, first_name="Ravi", last_name="Kumar")


@pytest.fixture
def other_patient(db):
    return make_user("pat2", Role.PATIENT, first_name="Sita", last_name="Menon")


@pytest.fixture
def medicine(db):
    return Medicine.objects.create(name="Paracetamol", strength="500 mg", unit_price=Decimal("2.50"))


def slot(days_ahead=1, hour=10, minute=0):
    day = timezone.localdate() + timedelta(days=days_ahead)
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


@pytest.fixture
def tomorrow_10():
    return slot(1, 10)


@pytest.fixture
def appointment(doctor, patient, tomorrow_10):
    return book_appointment(patient=patient, doctor=doctor, start=tomorrow_10, booked_by=patient)


@pytest.fixture
def checked_in(appointment):
    appointment.status = Appointment.Status.CHECKED_IN
    appointment.save()
    return appointment


@pytest.fixture
def client_for(client):
    def _login(user):
        client.force_login(user)
        return client

    return _login


@pytest.fixture
def api():
    return APIClient()
