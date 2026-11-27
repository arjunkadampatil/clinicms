import hmac
from datetime import timedelta
from io import StringIO

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.management import call_command
from django.db.models import Count, Q
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from appointments.models import Appointment
from billing.models import Invoice
from core.analytics import appointments_per_week, paid_revenue, revenue_per_week
from prescriptions.models import Prescription
from users.models import Role, User
from users.permissions import has_role

Status = Appointment.Status

FEATURES = [
    (
        "calendar",
        "No double-booking",
        "A database constraint plus row locking guarantee one patient per doctor slot, even under concurrent bookings.",
    ),
    ("clock", "Real availability", "Doctors set weekly hours; patients only ever see slots that are genuinely free."),
    ("pill", "Digital prescriptions", "Structured medicines, dosage and duration, downloadable as a clean PDF."),
    (
        "receipt",
        "Automatic invoices",
        "Consultation fee plus dispensed medicines are billed the moment a consult ends, with a PDF.",
    ),
    (
        "shield",
        "Role-based access",
        "Admin, doctor, receptionist and patient each get their own dashboard and permissions via Django groups.",
    ),
    ("code", "REST API + JWT", "Book, check in and complete appointments programmatically. Swagger docs included."),
]

ROLES = [
    ("Admin", "Revenue and appointment trends, doctor workload, user management."),
    ("Receptionist", "Today's queue, walk-in registration, check-in and payment collection."),
    ("Doctor", "Personal schedule, calendar, consultation notes and e-prescriptions."),
    ("Patient", "Self-service booking, visit history, prescriptions and invoices."),
]

PREVIEW_QUEUE = [
    ("AK", "Aarav Khanna", "09:30 AM · Dr. Ananya Sharma", "completed", "Completed"),
    ("PS", "Pooja Singh", "10:00 AM · Dr. Rohan Mehta", "checked_in", "Checked in"),
    ("RV", "Rahul Verma", "10:30 AM · Dr. Priya Nair", "booked", "Booked"),
    ("NI", "Neha Iyer", "11:00 AM · Dr. Vikram Singh", "booked", "Booked"),
]


def landing(request):
    stats = {
        "doctors": User.objects.filter(role=Role.DOCTOR, is_active=True).count(),
        "patients": User.objects.filter(role=Role.PATIENT).count(),
        "appointments": Appointment.objects.filter(status=Status.COMPLETED).count(),
    }
    doctors = User.objects.filter(role=Role.DOCTOR, is_active=True)[:4]
    return render(
        request,
        "core/landing.html",
        {"stats": stats, "doctors": doctors, "features": FEATURES, "roles": ROLES, "preview": PREVIEW_QUEUE},
    )


@login_required
def dashboard(request):
    user = request.user
    if has_role(user, Role.ADMIN, Role.RECEPTIONIST):
        return _front_desk_dashboard(request)
    if has_role(user, Role.DOCTOR):
        return _doctor_dashboard(request)
    if has_role(user, Role.PATIENT):
        return _patient_dashboard(request)
    return redirect("landing")


def _front_desk_dashboard(request):
    today = timezone.localdate()
    month_start = today.replace(day=1)
    todays = Appointment.objects.filter(start__date=today).select_related("patient", "doctor").order_by("start")
    invoices = Invoice.objects.all()
    unpaid = invoices.filter(status=Invoice.Status.UNPAID)
    new_patients = User.objects.filter(role=Role.PATIENT, date_joined__date__gte=month_start).count()
    context = {
        "kpis": [
            {
                "label": "Today's appointments",
                "value": todays.exclude(status=Status.CANCELLED).count(),
                "hint": f"{todays.filter(status=Status.CHECKED_IN).count()} waiting",
                "icon": "calendar",
            },
            {
                "label": "Revenue this month",
                "value": paid_revenue(invoices.filter(paid_at__date__gte=month_start)),
                "money": True,
                "hint": "Paid invoices",
                "icon": "wallet",
            },
            {
                "label": "Patients",
                "value": User.objects.filter(role=Role.PATIENT).count(),
                "hint": f"{new_patients} new this month",
                "icon": "users",
            },
            {
                "label": "Unpaid invoices",
                "value": unpaid.count(),
                "hint": "Awaiting payment",
                "icon": "receipt",
            },
        ],
        "queue": todays.filter(
            Q(status__in=Appointment.ACTIVE_STATUSES)
            | Q(status=Status.COMPLETED, invoice__status=Invoice.Status.UNPAID)
        ).select_related("invoice")[:12],
        "todays_total": todays.exclude(status=Status.CANCELLED).count(),
        "recent_unpaid": unpaid.select_related("appointment__patient")[:5],
        "appointments_chart": appointments_per_week(Appointment.objects.all()),
        "revenue_chart": revenue_per_week(invoices),
        "doctor_load": User.objects.filter(role=Role.DOCTOR, is_active=True)
        .annotate(
            today_count=Count(
                "appointments_as_doctor",
                filter=Q(appointments_as_doctor__start__date=today)
                & ~Q(appointments_as_doctor__status=Status.CANCELLED),
            )
        )
        .order_by("-today_count"),
    }
    return render(request, "core/dashboard_front_desk.html", context)


def _doctor_dashboard(request):
    doctor = request.user
    today = timezone.localdate()
    week_start = today - timedelta(days=today.weekday())
    mine = Appointment.objects.filter(doctor=doctor)
    todays = mine.filter(start__date=today).select_related("patient").order_by("start")
    context = {
        "kpis": [
            {
                "label": "Today's appointments",
                "value": todays.exclude(status=Status.CANCELLED).count(),
                "hint": f"{todays.filter(status=Status.COMPLETED).count()} done",
                "icon": "calendar",
            },
            {
                "label": "Waiting now",
                "value": todays.filter(status=Status.CHECKED_IN).count(),
                "hint": "Checked in",
                "icon": "clock",
            },
            {
                "label": "Seen this week",
                "value": mine.filter(status=Status.COMPLETED, start__date__gte=week_start).count(),
                "hint": "Completed consultations",
                "icon": "check",
            },
            {
                "label": "My patients",
                "value": mine.values("patient").distinct().count(),
                "hint": "All time",
                "icon": "users",
            },
        ],
        "todays": todays,
        "upcoming": mine.filter(start__date__gt=today, status=Status.BOOKED)
        .select_related("patient")
        .order_by("start")[:6],
        "appointments_chart": appointments_per_week(mine),
    }
    return render(request, "core/dashboard_doctor.html", context)


def _patient_dashboard(request):
    patient = request.user
    mine = Appointment.objects.filter(patient=patient).select_related("doctor")
    upcoming = mine.filter(status__in=Appointment.ACTIVE_STATUSES, start__gte=timezone.now()).order_by("start")
    invoices = Invoice.objects.filter(appointment__patient=patient).select_related("appointment__doctor")
    context = {
        "next_appointment": upcoming.first(),
        "upcoming": upcoming[:5],
        "prescriptions": Prescription.objects.filter(appointment__patient=patient)
        .select_related("appointment__doctor")
        .prefetch_related("items")[:5],
        "invoices": invoices.prefetch_related("items")[:5],
        "kpis": [
            {"label": "Upcoming visits", "value": upcoming.count(), "icon": "calendar"},
            {"label": "Completed visits", "value": mine.filter(status=Status.COMPLETED).count(), "icon": "check"},
            {
                "label": "Prescriptions",
                "value": Prescription.objects.filter(appointment__patient=patient).count(),
                "icon": "pill",
            },
            {
                "label": "Unpaid invoices",
                "value": invoices.filter(status=Invoice.Status.UNPAID).count(),
                "icon": "receipt",
            },
        ],
    }
    return render(request, "core/dashboard_patient.html", context)


def error_403(request, exception=None):
    return render(request, "errors/403.html", status=403)


def error_404(request, exception=None):
    return render(request, "errors/404.html", status=404)


@never_cache
@require_GET
def cron_reseed(request):
    """Rebuild the demo data so "today" always has a live-looking queue. Called daily by Vercel Cron."""
    if not settings.DEMO_MODE or not settings.CRON_SECRET:
        raise Http404
    supplied = request.headers.get("Authorization", "")
    if not hmac.compare_digest(supplied.encode(), f"Bearer {settings.CRON_SECRET}".encode()):
        return JsonResponse({"detail": "Unauthorized"}, status=401)
    output = StringIO()
    call_command("seed_demo", reset=True, stdout=output)
    return JsonResponse({"ok": True, "detail": output.getvalue().strip()})
