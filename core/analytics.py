from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from django.utils import timezone

from appointments.models import Appointment
from billing.models import Invoice, InvoiceItem

LINE_TOTAL = ExpressionWrapper(
    F("quantity") * F("unit_price"), output_field=DecimalField(max_digits=12, decimal_places=2)
)


def week_starts(weeks):
    today = timezone.localdate()
    this_monday = today - timedelta(days=today.weekday())
    return [this_monday - timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]


def _bucket(day, starts):
    monday = day - timedelta(days=day.weekday())
    return monday if monday in starts else None


def appointments_per_week(queryset, weeks=8):
    starts = week_starts(weeks)
    counts = defaultdict(int)
    rows = queryset.exclude(status=Appointment.Status.CANCELLED).filter(
        start__date__gte=starts[0], start__date__lt=starts[-1] + timedelta(days=7)
    )
    for start in rows.values_list("start", flat=True):
        key = _bucket(timezone.localtime(start).date(), starts)
        if key:
            counts[key] += 1
    return _series(starts, [counts[d] for d in starts])


def _series(starts, values):
    labels = [d.strftime("%d %b") for d in starts]
    return {
        "series": {"labels": labels, "values": values},
        "rows": list(zip(labels, values, strict=True)),
        "total": sum(values),
    }


def paid_revenue(invoices):
    invoices = invoices.filter(status=Invoice.Status.PAID)
    gross = InvoiceItem.objects.filter(invoice__in=invoices).aggregate(t=Sum(LINE_TOTAL))["t"] or Decimal("0")
    discount = invoices.aggregate(t=Sum("discount"))["t"] or Decimal("0")
    return gross - discount


def revenue_per_week(invoices, weeks=8):
    starts = week_starts(weeks)
    totals = defaultdict(Decimal)
    paid = invoices.filter(
        status=Invoice.Status.PAID,
        paid_at__date__gte=starts[0],
        paid_at__date__lt=starts[-1] + timedelta(days=7),
    )
    for row in InvoiceItem.objects.filter(invoice__in=paid).values("invoice__paid_at").annotate(t=LINE_TOTAL):
        key = _bucket(timezone.localtime(row["invoice__paid_at"]).date(), starts)
        if key:
            totals[key] += row["t"]
    for paid_at, discount in paid.values_list("paid_at", "discount"):
        key = _bucket(timezone.localtime(paid_at).date(), starts)
        if key:
            totals[key] -= discount
    return _series(starts, [float(totals[d]) for d in starts])
