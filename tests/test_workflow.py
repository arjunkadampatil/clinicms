from decimal import Decimal

import pytest
from django.urls import reverse

from appointments.models import Appointment
from appointments.services import TransitionError, allowed_transitions, transition
from billing.models import Invoice
from billing.services import generate_invoice, mark_paid, next_invoice_number
from prescriptions.models import Prescription, PrescriptionItem

Status = Appointment.Status


class TestStatusFlow:
    def test_front_desk_can_check_in(self, appointment, receptionist):
        assert allowed_transitions(appointment, receptionist) == {Status.CHECKED_IN, Status.CANCELLED}
        transition(appointment, Status.CHECKED_IN, receptionist)
        appointment.refresh_from_db()
        assert appointment.status == Status.CHECKED_IN
        assert appointment.checked_in_at is not None

    def test_patient_may_only_cancel_own_booking(self, appointment, patient, other_patient):
        assert allowed_transitions(appointment, patient) == {Status.CANCELLED}
        assert allowed_transitions(appointment, other_patient) == set()

    def test_patient_cannot_check_themselves_in(self, appointment, patient):
        with pytest.raises(TransitionError, match="not allowed"):
            transition(appointment, Status.CHECKED_IN, patient)

    def test_cannot_skip_check_in(self, appointment, doctor):
        with pytest.raises(TransitionError, match="Cannot move"):
            transition(appointment, Status.COMPLETED, doctor)

    def test_only_the_assigned_doctor_completes(self, checked_in, doctor, other_doctor):
        assert Status.COMPLETED in allowed_transitions(checked_in, doctor)
        assert allowed_transitions(checked_in, other_doctor) == set()

    def test_terminal_states_are_final(self, appointment, receptionist):
        transition(appointment, Status.CANCELLED, receptionist)
        with pytest.raises(TransitionError):
            transition(appointment, Status.CHECKED_IN, receptionist)

    def test_cancellation_emails_patient(
        self, appointment, receptionist, mailoutbox, django_capture_on_commit_callbacks
    ):
        with django_capture_on_commit_callbacks(execute=True):
            transition(appointment, Status.CANCELLED, receptionist)
        assert any("cancelled" in m.subject.lower() for m in mailoutbox)


class TestBilling:
    def test_completion_generates_invoice_with_fee_and_medicines(self, checked_in, doctor, medicine):
        rx = Prescription.objects.create(appointment=checked_in, diagnosis="Viral fever")
        PrescriptionItem.objects.create(prescription=rx, medicine=medicine, quantity=10)
        transition(checked_in, Status.COMPLETED, doctor)

        invoice = checked_in.invoice
        kinds = sorted(invoice.items.values_list("kind", flat=True))
        assert kinds == ["consultation", "medicine"]
        assert invoice.subtotal == Decimal("525.00")  # 500 fee + 10 × 2.50
        assert invoice.status == Invoice.Status.UNPAID

    def test_medicine_price_is_frozen_at_prescription_time(self, checked_in, medicine):
        rx = Prescription.objects.create(appointment=checked_in, diagnosis="x")
        item = PrescriptionItem.objects.create(prescription=rx, medicine=medicine, quantity=2)
        medicine.unit_price = Decimal("99")
        medicine.save()
        assert item.unit_price == Decimal("2.50")

    def test_discount_reduces_total_but_never_below_zero(self, checked_in, doctor):
        transition(checked_in, Status.COMPLETED, doctor)
        invoice = checked_in.invoice
        invoice.discount = Decimal("10000")
        assert invoice.total == Decimal("0")

    def test_regenerating_unpaid_invoice_rebuilds_lines(self, checked_in, doctor):
        transition(checked_in, Status.COMPLETED, doctor)
        invoice = generate_invoice(checked_in)
        assert invoice.items.count() == 1

    def test_paid_invoice_is_never_rebuilt(self, checked_in, doctor, medicine):
        transition(checked_in, Status.COMPLETED, doctor)
        mark_paid(checked_in.invoice, Invoice.PaymentMethod.UPI)
        rx = Prescription.objects.create(appointment=checked_in, diagnosis="x")
        PrescriptionItem.objects.create(prescription=rx, medicine=medicine, quantity=5)
        assert generate_invoice(checked_in).items.count() == 1

    def test_invoice_numbers_are_sequential_per_month(self, checked_in, doctor):
        transition(checked_in, Status.COMPLETED, doctor)
        first = checked_in.invoice
        assert first.number.endswith("-0001")
        assert next_invoice_number(first.issued_at).endswith("-0002")


class TestConsultationView:
    def test_doctor_completes_consultation_end_to_end(self, client_for, checked_in, doctor, medicine):
        client = client_for(doctor)
        url = reverse("prescriptions:consult", args=[checked_in.pk])
        data = {
            "notes": "BP 120/80",
            "diagnosis": "Acute gastritis",
            "advice": "Light diet",
            "follow_up_in_days": "7",
            "items-TOTAL_FORMS": "2",
            "items-INITIAL_FORMS": "0",
            "items-MIN_NUM_FORMS": "0",
            "items-MAX_NUM_FORMS": "1000",
            "items-0-medicine": medicine.pk,
            "items-0-frequency": "1-0-1",
            "items-0-duration_days": "5",
            "items-0-quantity": "10",
            "items-0-instructions": "After food",
            # second row left untouched, exactly as the browser submits it
            "items-1-medicine": "",
            "items-1-frequency": "1-0-1",
            "items-1-duration_days": "5",
            "items-1-quantity": "10",
            "items-1-instructions": "",
        }
        response = client.post(url, data)
        assert response.status_code == 302
        checked_in.refresh_from_db()
        assert checked_in.status == Status.COMPLETED
        assert checked_in.notes == "BP 120/80"
        assert checked_in.prescription.items.count() == 1
        assert checked_in.invoice.subtotal == Decimal("525.00")

    def test_consult_requires_check_in(self, client_for, appointment, doctor):
        response = client_for(doctor).get(reverse("prescriptions:consult", args=[appointment.pk]))
        assert response.status_code == 302

    def test_receptionist_collects_payment_with_discount(self, client_for, checked_in, doctor, receptionist):
        transition(checked_in, Status.COMPLETED, doctor)
        invoice = checked_in.invoice
        response = client_for(receptionist).post(
            reverse("billing:pay", args=[invoice.pk]), {"payment_method": "upi", "discount": "50"}
        )
        assert response.status_code == 302
        invoice.refresh_from_db()
        assert invoice.status == Invoice.Status.PAID
        assert invoice.total == Decimal("450.00")

    def test_discount_cannot_exceed_subtotal(self, client_for, checked_in, doctor, receptionist):
        transition(checked_in, Status.COMPLETED, doctor)
        invoice = checked_in.invoice
        client_for(receptionist).post(
            reverse("billing:pay", args=[invoice.pk]), {"payment_method": "cash", "discount": "9999"}
        )
        invoice.refresh_from_db()
        assert invoice.status == Invoice.Status.UNPAID
