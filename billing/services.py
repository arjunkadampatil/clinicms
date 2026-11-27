from django.db import transaction
from django.utils import timezone

from .models import Invoice, InvoiceItem


def next_invoice_number(when):
    prefix = f"INV-{when:%Y%m}-"
    last = (
        Invoice.objects.filter(number__startswith=prefix).order_by("-number").values_list("number", flat=True).first()
    )
    seq = int(last.rsplit("-", 1)[1]) + 1 if last else 1
    return f"{prefix}{seq:04d}"


@transaction.atomic
def generate_invoice(appointment, issued_at=None):
    """Create (or rebuild) the invoice for a completed consultation.

    Lines: the doctor's consultation fee plus every medicine on the prescription.
    """
    issued_at = issued_at or timezone.now()
    invoice, created = Invoice.objects.get_or_create(
        appointment=appointment,
        defaults={"number": next_invoice_number(issued_at), "issued_at": issued_at},
    )
    if not created:
        if invoice.status == Invoice.Status.PAID:
            return invoice
        invoice.items.all().delete()

    lines = [
        InvoiceItem(
            invoice=invoice,
            kind=InvoiceItem.Kind.CONSULTATION,
            description=f"{appointment.get_appointment_type_display()} — {appointment.doctor}",
            quantity=1,
            unit_price=appointment.doctor.consultation_fee,
        )
    ]
    prescription = getattr(appointment, "prescription", None)
    if prescription is not None:
        for item in prescription.items.select_related("medicine"):
            lines.append(
                InvoiceItem(
                    invoice=invoice,
                    kind=InvoiceItem.Kind.MEDICINE,
                    description=str(item.medicine),
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                )
            )
    InvoiceItem.objects.bulk_create(lines)
    return invoice


def mark_paid(invoice, method, when=None):
    invoice.status = Invoice.Status.PAID
    invoice.payment_method = method
    invoice.paid_at = when or timezone.now()
    invoice.save(update_fields=["status", "payment_method", "paid_at"])
    return invoice
