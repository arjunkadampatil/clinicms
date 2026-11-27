from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from appointments.models import Appointment
from appointments.services import TransitionError, transition
from core.pdf import render_pdf
from users.models import Role
from users.permissions import has_role, role_required

from .forms import ConsultationForm, PrescriptionItemFormSet
from .models import Prescription


def visible_prescriptions(user):
    qs = Prescription.objects.select_related("appointment__patient", "appointment__doctor")
    if has_role(user, Role.ADMIN, Role.RECEPTIONIST):
        return qs
    if has_role(user, Role.DOCTOR):
        return qs.filter(appointment__doctor=user)
    return qs.filter(appointment__patient=user)


@role_required(Role.DOCTOR)
def consult(request, appointment_pk):
    appointment = get_object_or_404(
        Appointment.objects.select_related("patient"), pk=appointment_pk, doctor=request.user
    )
    if appointment.status != Appointment.Status.CHECKED_IN:
        messages.error(request, "The patient must be checked in before the consultation can be recorded.")
        return redirect("appointments:detail", pk=appointment.pk)

    form = ConsultationForm(request.POST or None, initial={"notes": appointment.notes})
    formset = PrescriptionItemFormSet(request.POST or None, prefix="items")
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        try:
            with transaction.atomic():
                prescription = form.save(commit=False)
                prescription.appointment = appointment
                prescription.save()
                formset.instance = prescription
                formset.save()
                appointment.notes = form.cleaned_data["notes"]
                appointment.save(update_fields=["notes"])
                transition(appointment, Appointment.Status.COMPLETED, request.user)
        except TransitionError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Consultation completed. Prescription and invoice generated.")
            return redirect("appointments:detail", pk=appointment.pk)
    history = (
        Appointment.objects.filter(patient=appointment.patient, status=Appointment.Status.COMPLETED)
        .select_related("doctor", "prescription")
        .order_by("-start")[:5]
    )
    return render(
        request,
        "prescriptions/consult.html",
        {"a": appointment, "form": form, "formset": formset, "history": history},
    )


@login_required
def prescription_list(request):
    qs = visible_prescriptions(request.user).prefetch_related("items__medicine")
    query = request.GET.get("q", "").strip()
    if query:
        qs = qs.filter(
            Q(diagnosis__icontains=query)
            | Q(appointment__patient__first_name__icontains=query)
            | Q(appointment__patient__last_name__icontains=query)
            | Q(items__medicine__name__icontains=query)
        ).distinct()
    page = Paginator(qs, 12).get_page(request.GET.get("page"))
    return render(request, "prescriptions/list.html", {"page": page, "query": query})


@login_required
def prescription_pdf(request, pk):
    prescription = get_object_or_404(visible_prescriptions(request.user), pk=pk)
    items = prescription.items.select_related("medicine")
    return render_pdf(
        "pdf/prescription.html",
        {"p": prescription, "a": prescription.appointment, "items": items, "clinic": settings.CLINIC},
        f"prescription-{prescription.pk}.pdf",
        inline=request.GET.get("download") != "1",
    )
