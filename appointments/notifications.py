import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


def _send(subject, template, appointment, recipients):
    recipients = [r for r in recipients if r]
    if not recipients:
        return
    body = render_to_string(template, {"a": appointment, "clinic": settings.CLINIC})
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, recipients)
    except Exception:
        logger.exception("Could not send %s email for appointment %s", template, appointment.pk)


def send_booking_confirmation(appointment):
    _send(
        f"Appointment confirmed with {appointment.doctor}",
        "emails/booking_confirmation.txt",
        appointment,
        [appointment.patient.email, appointment.doctor.email],
    )


def send_cancellation_notice(appointment):
    _send(
        f"Appointment cancelled with {appointment.doctor}",
        "emails/cancellation.txt",
        appointment,
        [appointment.patient.email, appointment.doctor.email],
    )
