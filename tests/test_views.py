from datetime import date
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.urls import reverse

from appointments.models import Appointment, DoctorAvailability
from appointments.services import transition
from billing.models import Invoice
from core.templatetags.clinic import indian_grouping, money
from prescriptions.models import Prescription, PrescriptionItem
from users.models import Role, User

from .conftest import slot


def test_landing_page_is_public(client, db):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Try the live demo" in response.content


def test_login_page_shows_demo_accounts(client, db):
    response = client.get("/login/")
    assert b"Demo@1234" in response.content
    assert b'data-username="doctor"' in response.content


def test_signup_creates_patient_and_logs_in(client, db):
    response = client.post(
        "/signup/",
        {
            "first_name": "Neha",
            "last_name": "Gupta",
            "username": "nehag",
            "email": "neha@example.com",
            "password1": "Sup3r!secret",
            "password2": "Sup3r!secret",
        },
    )
    assert response.status_code == 302
    user = User.objects.get(username="nehag")
    assert user.role == Role.PATIENT
    assert list(user.groups.values_list("name", flat=True)) == ["patient"]


def test_booking_form_end_to_end(client, patient, doctor):
    client.force_login(patient)
    start = slot(3, 9, 0)
    response = client.post(
        "/appointments/book/",
        {"doctor": doctor.pk, "date": start.date(), "slot": start.isoformat(), "appointment_type": "consultation"},
    )
    assert response.status_code == 302
    assert Appointment.objects.filter(patient=patient, start=start).exists()


def test_booking_form_shows_conflict_error(client, appointment, other_patient, doctor):
    client.force_login(other_patient)
    response = client.post(
        "/appointments/book/",
        {
            "doctor": doctor.pk,
            "date": appointment.start.date(),
            "slot": appointment.start.isoformat(),
            "appointment_type": "consultation",
        },
    )
    assert response.status_code == 200
    assert b"just booked" in response.content


def test_front_desk_booking_needs_patient(client, receptionist, doctor):
    client.force_login(receptionist)
    start = slot(1)
    response = client.post(
        "/appointments/book/",
        {"doctor": doctor.pk, "date": start.date(), "slot": start.isoformat(), "appointment_type": "consultation"},
    )
    assert response.status_code == 200
    assert not Appointment.objects.exists()


def test_receptionist_checks_patient_in(client, appointment, receptionist):
    client.force_login(receptionist)
    client.post(f"/appointments/{appointment.pk}/check-in/")
    appointment.refresh_from_db()
    assert appointment.status == Appointment.Status.CHECKED_IN


def test_appointment_list_search_and_filters(client, appointment, receptionist):
    client.force_login(receptionist)
    assert b"Ravi Kumar" in client.get("/appointments/?q=ravi").content
    assert b"Ravi Kumar" not in client.get("/appointments/?q=zzz").content
    assert b"Ravi Kumar" not in client.get("/appointments/?status=cancelled").content
    response = client.get(f"/appointments/?date={appointment.start.date()}&doctor={appointment.doctor_id}")
    assert b"Ravi Kumar" in response.content


def test_calendar_feed(client, appointment, doctor):
    client.force_login(doctor)
    day = appointment.start.date()
    response = client.get(f"/appointments/calendar/events/?start={day}T00:00:00&end={day}T23:59:00")
    events = response.json()
    assert len(events) == 1 and events[0]["id"] == appointment.pk
    assert client.get("/appointments/calendar/events/").status_code == 400


def test_dashboards_render_for_every_role(client, checked_in, admin_user, receptionist, doctor, patient):
    transition(checked_in, Appointment.Status.COMPLETED, doctor)
    for user, text in [
        (admin_user, b"Revenue trend"),
        (receptionist, b"Today's queue"),
        (doctor, b"Today's schedule"),
        (patient, b"Recent prescriptions"),
    ]:
        client.force_login(user)
        response = client.get("/dashboard/")
        assert response.status_code == 200
        assert text in response.content


def test_patient_registration_by_front_desk(client, receptionist):
    client.force_login(receptionist)
    response = client.post("/patients/new/", {"first_name": "Om", "last_name": "Prakash"})
    assert response.status_code == 302
    created = User.objects.get(first_name="Om")
    assert created.role == Role.PATIENT and not created.has_usable_password()


def test_patient_list_search(client, receptionist, patient, other_patient):
    client.force_login(receptionist)
    content = client.get("/patients/?q=sita").content
    assert b"Sita Menon" in content and b"Ravi Kumar" not in content


def test_doctor_updates_availability(client, doctor):
    client.force_login(doctor)
    existing = list(DoctorAvailability.objects.filter(doctor=doctor))
    data = {
        "form-TOTAL_FORMS": str(len(existing) + 1),
        "form-INITIAL_FORMS": str(len(existing)),
        "form-MIN_NUM_FORMS": "0",
        "form-MAX_NUM_FORMS": "1000",
    }
    for i, w in enumerate(existing):
        data.update(
            {
                f"form-{i}-id": w.pk,
                f"form-{i}-weekday": w.weekday,
                f"form-{i}-start_time": "09:00",
                f"form-{i}-end_time": "12:00",
                f"form-{i}-slot_minutes": "30",
                f"form-{i}-DELETE": "on" if i == 0 else "",
            }
        )
    n = len(existing)
    data.update(
        {
            f"form-{n}-weekday": "0",
            f"form-{n}-start_time": "17:00",
            f"form-{n}-end_time": "19:00",
            f"form-{n}-slot_minutes": "20",
        }
    )
    assert client.post("/availability/", data).status_code == 302
    assert DoctorAvailability.objects.filter(doctor=doctor).count() == len(existing)
    assert DoctorAvailability.objects.filter(doctor=doctor, start_time="17:00").exists()


def test_availability_rejects_inverted_window(client, doctor):
    client.force_login(doctor)
    data = {
        "form-TOTAL_FORMS": "1",
        "form-INITIAL_FORMS": "0",
        "form-MIN_NUM_FORMS": "0",
        "form-MAX_NUM_FORMS": "1000",
        "form-0-weekday": "1",
        "form-0-start_time": "18:00",
        "form-0-end_time": "09:00",
        "form-0-slot_minutes": "30",
    }
    response = client.post("/availability/", data)
    assert response.status_code == 200
    assert b"End time must be after start time" in response.content


def test_profile_update(client, patient):
    client.force_login(patient)
    client.post("/profile/", {"first_name": "Ravi", "last_name": "K", "email": "r@example.com", "blood_group": "O+"})
    patient.refresh_from_db()
    assert patient.blood_group == "O+"


@pytest.fixture
def completed(checked_in, doctor, medicine):
    rx = Prescription.objects.create(appointment=checked_in, diagnosis="Viral fever", advice="Rest")
    PrescriptionItem.objects.create(prescription=rx, medicine=medicine, quantity=6)
    transition(checked_in, Appointment.Status.COMPLETED, doctor)
    return checked_in


def test_prescription_pdf(client, completed, patient):
    client.force_login(patient)
    response = client.get(reverse("prescriptions:pdf", args=[completed.prescription.pk]) + "?download=1")
    assert response["Content-Type"] == "application/pdf"
    assert response["Content-Disposition"].startswith("attachment")
    assert response.content.startswith(b"%PDF")


def test_invoice_pdf(client, completed, receptionist):
    client.force_login(receptionist)
    response = client.get(reverse("billing:pdf", args=[completed.invoice.pk]))
    assert response.content.startswith(b"%PDF")
    assert response["Content-Disposition"].startswith("inline")


def test_other_patient_cannot_download_pdf(client, completed, other_patient):
    client.force_login(other_patient)
    assert client.get(reverse("prescriptions:pdf", args=[completed.prescription.pk])).status_code == 404
    assert client.get(reverse("billing:pdf", args=[completed.invoice.pk])).status_code == 404


def test_invoice_and_prescription_lists(client, completed, patient):
    client.force_login(patient)
    assert completed.invoice.number.encode() in client.get("/invoices/?status=unpaid").content
    assert b"Viral fever" in client.get("/prescriptions/?q=paracetamol").content


@pytest.mark.parametrize(
    "value,expected",
    [(0, "0"), (999, "999"), (1000, "1,000"), (123456, "1,23,456"), (12345678, "1,23,45,678"), (-1500, "-1,500")],
)
def test_indian_number_grouping(value, expected):
    assert indian_grouping(value) == expected


def test_money_filter():
    assert money(Decimal("150000.40")) == "₹1,50,000"


def test_user_helpers(doctor, patient):
    assert doctor.display_name == "Dr. Asha Rao"
    assert patient.initials == "RK"
    assert patient.age is None
    patient.date_of_birth = date(2000, 1, 1)
    assert patient.age >= 25


def test_seed_demo_command(db):
    call_command("seed_demo", patients=4, days_back=3, days_ahead=2, verbosity=0)
    assert User.objects.filter(username__in=["admin", "doctor", "reception", "patient"]).count() == 4
    assert Appointment.objects.exists()
    assert Invoice.objects.filter(appointment__patient__username="patient", status="unpaid").exists()
    before = Appointment.objects.count()
    call_command("seed_demo", verbosity=0)
    assert Appointment.objects.count() == before
