from datetime import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from users.models import Role, User
from users.permissions import has_role, role_required

from .forms import BookingForm
from .models import Appointment
from .services import BookingError, TransitionError, allowed_transitions, book_appointment, transition


def visible_appointments(user):
    qs = Appointment.objects.select_related("patient", "doctor")
    if has_role(user, Role.ADMIN, Role.RECEPTIONIST):
        return qs
    if has_role(user, Role.DOCTOR):
        return qs.filter(doctor=user)
    return qs.filter(patient=user)


@login_required
def appointment_list(request):
    qs = visible_appointments(request.user)
    query = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    day = parse_date(request.GET.get("date", "") or "")
    doctor_id = request.GET.get("doctor", "")

    if query:
        qs = qs.filter(
            Q(patient__first_name__icontains=query)
            | Q(patient__last_name__icontains=query)
            | Q(doctor__first_name__icontains=query)
            | Q(doctor__last_name__icontains=query)
            | Q(reason__icontains=query)
        )
    if status in Appointment.Status.values:
        qs = qs.filter(status=status)
    if day:
        qs = qs.filter(start__date=day)
    if doctor_id.isdigit():
        qs = qs.filter(doctor_id=doctor_id)

    page = Paginator(qs.order_by("-start"), 15).get_page(request.GET.get("page"))
    context = {
        "page": page,
        "query": query,
        "status": status,
        "date": day,
        "doctor_id": doctor_id,
        "statuses": Appointment.Status.choices,
        "doctors": User.objects.filter(role=Role.DOCTOR)
        if has_role(request.user, Role.ADMIN, Role.RECEPTIONIST)
        else None,
    }
    return render(request, "appointments/list.html", context)


@role_required(Role.PATIENT, Role.ADMIN, Role.RECEPTIONIST)
def book(request):
    front_desk = has_role(request.user, Role.ADMIN, Role.RECEPTIONIST)
    initial = {"date": timezone.localdate()}
    for key in ("doctor", "patient"):
        if request.GET.get(key, "").isdigit():
            initial[key] = request.GET[key]
    form = BookingForm(request.POST or None, initial=initial, for_front_desk=front_desk)

    if request.method == "POST" and form.is_valid():
        patient = form.cleaned_data["patient"] if front_desk else request.user
        try:
            appointment = book_appointment(
                patient=patient,
                doctor=form.cleaned_data["doctor"],
                start=form.cleaned_data["slot"],
                booked_by=request.user,
                appointment_type=form.cleaned_data["appointment_type"],
                reason=form.cleaned_data["reason"],
            )
        except BookingError as exc:
            form.add_error(None, str(exc))
        else:
            messages.success(
                request,
                f"Booked with {appointment.doctor} on "
                f"{timezone.localtime(appointment.start):%a %d %b, %I:%M %p}. Confirmation email sent.",
            )
            return redirect("appointments:detail", pk=appointment.pk)
    return render(request, "appointments/book.html", {"form": form, "front_desk": front_desk})


@login_required
def detail(request, pk):
    appointment = get_object_or_404(visible_appointments(request.user), pk=pk)
    context = {
        "a": appointment,
        "actions": allowed_transitions(appointment, request.user),
        "prescription": getattr(appointment, "prescription", None),
        "invoice": getattr(appointment, "invoice", None),
    }
    return render(request, "appointments/detail.html", context)


@require_POST
@login_required
def change_status(request, pk, action):
    appointment = get_object_or_404(visible_appointments(request.user), pk=pk)
    new_status = {"check-in": Appointment.Status.CHECKED_IN, "cancel": Appointment.Status.CANCELLED}.get(action)
    if new_status is None:
        raise PermissionDenied
    try:
        transition(appointment, new_status, request.user)
    except TransitionError as exc:
        messages.error(request, str(exc))
    else:
        verb = "checked in" if new_status == Appointment.Status.CHECKED_IN else "cancelled"
        messages.success(request, f"Appointment #{appointment.pk} {verb}.")
    return redirect(request.POST.get("next") or reverse("appointments:detail", args=[pk]))


@role_required(Role.DOCTOR, Role.ADMIN, Role.RECEPTIONIST)
def calendar(request):
    doctors = None
    if has_role(request.user, Role.ADMIN, Role.RECEPTIONIST):
        doctors = User.objects.filter(role=Role.DOCTOR, is_active=True)
    return render(request, "appointments/calendar.html", {"doctors": doctors})


STATUS_COLORS = {
    "booked": "#4F46E5",
    "checked_in": "#0891B2",
    "completed": "#059669",
    "cancelled": "#94A3B8",
}


@role_required(Role.DOCTOR, Role.ADMIN, Role.RECEPTIONIST)
def calendar_events(request):
    def parse(value):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (AttributeError, ValueError):
            return None
        return timezone.make_aware(parsed) if timezone.is_naive(parsed) else parsed

    start, end = parse(request.GET.get("start")), parse(request.GET.get("end"))
    if not start or not end:
        return JsonResponse({"error": "start and end are required"}, status=400)
    qs = visible_appointments(request.user).filter(start__gte=start, start__lt=end)
    doctor_id = request.GET.get("doctor", "")
    if doctor_id.isdigit():
        qs = qs.filter(doctor_id=doctor_id)
    show_doctor = not has_role(request.user, Role.DOCTOR) or has_role(request.user, Role.ADMIN)
    events = [
        {
            "id": a.pk,
            "title": f"{a.patient.get_full_name() or a.patient.username}" + (f" · {a.doctor}" if show_doctor else ""),
            "start": a.start.isoformat(),
            "end": a.end.isoformat(),
            "url": reverse("appointments:detail", args=[a.pk]),
            "color": STATUS_COLORS[a.status],
            "extendedProps": {"status": a.get_status_display()},
        }
        for a in qs
    ]
    return JsonResponse(events, safe=False)
