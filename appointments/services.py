from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone

from users.models import Role
from users.permissions import has_role

from .models import Appointment, DoctorAvailability
from .notifications import send_booking_confirmation, send_cancellation_notice

Status = Appointment.Status
User = get_user_model()


class BookingError(Exception):
    pass


class TransitionError(Exception):
    pass


def _windows(doctor, day):
    return DoctorAvailability.objects.filter(doctor=doctor, weekday=day.weekday())


def _slot_starts(window, day):
    start = timezone.make_aware(datetime.combine(day, window.start_time))
    end = timezone.make_aware(datetime.combine(day, window.end_time))
    step = timedelta(minutes=window.slot_minutes)
    while start + step <= end:
        yield start, step
        start += step


def available_slots(doctor, day, now=None):
    """Free slot start times for a doctor on a date, in clinic local time."""
    now = now or timezone.now()
    taken = set(
        Appointment.objects.filter(doctor=doctor, start__date=day, status__in=Appointment.ACTIVE_STATUSES).values_list(
            "start", flat=True
        )
    )
    slots = []
    for window in _windows(doctor, day):
        for start, _ in _slot_starts(window, day):
            if start > now and start not in taken:
                slots.append(start)
    return sorted(slots)


def _slot_length(doctor, start):
    local = timezone.localtime(start)
    for window in _windows(doctor, local.date()):
        for slot_start, step in _slot_starts(window, local.date()):
            if slot_start == start:
                return step
    return None


def book_appointment(*, patient, doctor, start, booked_by, appointment_type=Appointment.Type.CONSULTATION, reason=""):
    if doctor.role != Role.DOCTOR:
        raise BookingError("Selected user is not a doctor.")
    if patient.role != Role.PATIENT:
        raise BookingError("Appointments can only be booked for patients.")
    if timezone.is_naive(start):
        start = timezone.make_aware(start)
    if start <= timezone.now():
        raise BookingError("Please choose a time in the future.")

    length = _slot_length(doctor, start)
    if length is None:
        raise BookingError(f"{doctor} is not available at that time.")
    end = start + length

    with transaction.atomic():
        User.objects.select_for_update().filter(pk=doctor.pk).first()
        active = Appointment.objects.filter(status__in=Appointment.ACTIVE_STATUSES)
        if active.filter(doctor=doctor, start=start).exists():
            raise BookingError("That slot was just booked. Please pick another time.")
        if active.filter(patient=patient, start__lt=end, end__gt=start).exists():
            raise BookingError("The patient already has an appointment at that time.")
        try:
            with transaction.atomic():
                appointment = Appointment.objects.create(
                    patient=patient,
                    doctor=doctor,
                    start=start,
                    end=end,
                    appointment_type=appointment_type,
                    reason=reason,
                    booked_by=booked_by,
                )
        except IntegrityError as exc:
            raise BookingError("That slot was just booked. Please pick another time.") from exc
        transaction.on_commit(lambda: send_booking_confirmation(appointment))
    return appointment


def allowed_transitions(appointment, user):
    """Statuses this user may move the appointment to."""
    allowed = set()
    front_desk = has_role(user, Role.ADMIN, Role.RECEPTIONIST)
    is_doctor = has_role(user, Role.DOCTOR) and appointment.doctor_id == user.pk
    is_patient = appointment.patient_id == user.pk

    if appointment.status == Status.BOOKED:
        if front_desk:
            allowed |= {Status.CHECKED_IN, Status.CANCELLED}
        if is_doctor or is_patient:
            allowed.add(Status.CANCELLED)
    elif appointment.status == Status.CHECKED_IN:
        if is_doctor:
            allowed.add(Status.COMPLETED)
        if front_desk or is_doctor:
            allowed.add(Status.CANCELLED)
    return allowed


def transition(appointment, new_status, user):
    if not appointment.can_transition(new_status):
        raise TransitionError(
            f"Cannot move an appointment from {appointment.get_status_display()} to {Status(new_status).label}."
        )
    if new_status not in allowed_transitions(appointment, user):
        raise TransitionError("You are not allowed to perform this action.")

    now = timezone.now()
    appointment.status = new_status
    fields = ["status", "updated_at"]
    if new_status == Status.CHECKED_IN:
        appointment.checked_in_at = now
        fields.append("checked_in_at")
    elif new_status == Status.COMPLETED:
        appointment.completed_at = now
        fields.append("completed_at")
    elif new_status == Status.CANCELLED:
        appointment.cancelled_at = now
        fields.append("cancelled_at")
    appointment.save(update_fields=fields)

    if new_status == Status.COMPLETED:
        from billing.services import generate_invoice

        generate_invoice(appointment)
    elif new_status == Status.CANCELLED:
        transaction.on_commit(lambda: send_cancellation_notice(appointment))
    return appointment
