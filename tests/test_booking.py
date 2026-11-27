from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from appointments.models import Appointment
from appointments.services import BookingError, available_slots, book_appointment

from .conftest import slot

Status = Appointment.Status


def test_available_slots_follow_doctor_hours(doctor, tomorrow_10):
    slots = available_slots(doctor, tomorrow_10.date())
    assert len(slots) == 6  # 09:00–12:00 in 30-minute slots
    assert tomorrow_10 in slots


def test_booked_slot_disappears_from_availability(appointment, doctor):
    assert appointment.start not in available_slots(doctor, appointment.start.date())


def test_past_slots_are_never_offered(doctor):
    assert available_slots(doctor, slot(-1).date()) == []


def test_booking_sets_end_from_slot_length(appointment):
    assert appointment.end - appointment.start == timedelta(minutes=30)
    assert appointment.status == Status.BOOKED


def test_booking_sends_confirmation_email(doctor, patient, tomorrow_10, mailoutbox, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        book_appointment(patient=patient, doctor=doctor, start=tomorrow_10, booked_by=patient)
    assert len(mailoutbox) == 1
    assert set(mailoutbox[0].to) == {patient.email, doctor.email}
    assert "confirmed" in mailoutbox[0].subject.lower()


def test_double_booking_same_slot_is_rejected(appointment, other_patient, doctor):
    with pytest.raises(BookingError, match="just booked"):
        book_appointment(patient=other_patient, doctor=doctor, start=appointment.start, booked_by=other_patient)


def test_cancelled_slot_can_be_rebooked(appointment, other_patient, doctor):
    appointment.status = Status.CANCELLED
    appointment.save()
    rebooked = book_appointment(patient=other_patient, doctor=doctor, start=appointment.start, booked_by=other_patient)
    assert rebooked.pk != appointment.pk


def test_database_constraint_blocks_duplicates_even_without_service(appointment):
    with pytest.raises(IntegrityError), transaction.atomic():
        Appointment.objects.create(
            patient=appointment.patient, doctor=appointment.doctor, start=appointment.start, end=appointment.end
        )


def test_patient_cannot_be_in_two_places_at_once(appointment, other_doctor, patient):
    with pytest.raises(BookingError, match="already has an appointment"):
        book_appointment(patient=patient, doctor=other_doctor, start=appointment.start, booked_by=patient)


def test_booking_outside_availability_is_rejected(doctor, patient):
    with pytest.raises(BookingError, match="not available"):
        book_appointment(patient=patient, doctor=doctor, start=slot(1, 15), booked_by=patient)


def test_booking_off_the_slot_grid_is_rejected(doctor, patient):
    with pytest.raises(BookingError, match="not available"):
        book_appointment(patient=patient, doctor=doctor, start=slot(1, 10, 10), booked_by=patient)


def test_booking_in_the_past_is_rejected(doctor, patient):
    with pytest.raises(BookingError, match="future"):
        book_appointment(patient=patient, doctor=doctor, start=slot(-1, 10), booked_by=patient)


def test_only_doctors_can_be_booked(patient, other_patient):
    with pytest.raises(BookingError, match="not a doctor"):
        book_appointment(patient=patient, doctor=other_patient, start=slot(1), booked_by=patient)


def test_only_patients_can_be_booked_for(doctor, receptionist):
    with pytest.raises(BookingError, match="only be booked for patients"):
        book_appointment(patient=receptionist, doctor=doctor, start=slot(1), booked_by=receptionist)


def test_naive_datetimes_are_treated_as_clinic_time(doctor, patient, tomorrow_10):
    naive = timezone.localtime(tomorrow_10).replace(tzinfo=None)
    appointment = book_appointment(patient=patient, doctor=doctor, start=naive, booked_by=patient)
    assert appointment.start == tomorrow_10
