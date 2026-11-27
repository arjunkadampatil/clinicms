from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.paginator import Paginator
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404, redirect, render

from appointments.forms import AvailabilityFormSet
from appointments.models import Appointment, DoctorAvailability
from billing.models import Invoice
from prescriptions.models import Prescription

from .forms import DoctorProfileForm, LoginForm, PatientForm, PatientSignupForm, ProfileForm
from .models import Role, User
from .permissions import front_desk_required, has_role, role_required, staff_required

DEMO_ACCOUNTS = [
    {"role": "Admin", "username": "admin", "password": "Demo@1234", "icon": "shield"},
    {"role": "Doctor", "username": "doctor", "password": "Demo@1234", "icon": "stethoscope"},
    {"role": "Receptionist", "username": "reception", "password": "Demo@1234", "icon": "desk"},
    {"role": "Patient", "username": "patient", "password": "Demo@1234", "icon": "user"},
]


class ClinicLoginView(LoginView):
    template_name = "users/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["demo_accounts"] = DEMO_ACCOUNTS
        return context


def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = PatientSignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(request, "Welcome to ClinicMS! Book your first appointment below.")
        return redirect("appointments:book")
    return render(request, "users/signup.html", {"form": form})


@login_required
def profile(request):
    form_class = DoctorProfileForm if has_role(request.user, Role.DOCTOR) else ProfileForm
    form = form_class(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profile updated.")
        return redirect("profile")
    return render(request, "users/profile.html", {"form": form})


def _visible_patients(user):
    patients = User.objects.filter(role=Role.PATIENT)
    if has_role(user, Role.ADMIN, Role.RECEPTIONIST):
        return patients
    return patients.filter(appointments_as_patient__doctor=user).distinct()


@staff_required
def patient_list(request):
    query = request.GET.get("q", "").strip()
    patients = _visible_patients(request.user).annotate(
        visits=Count("appointments_as_patient", filter=Q(appointments_as_patient__status="completed")),
        last_visit=Max("appointments_as_patient__start"),
    )
    if query:
        patients = patients.filter(
            Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(username__icontains=query)
            | Q(phone__icontains=query)
            | Q(email__icontains=query)
        )
    page = Paginator(patients.order_by("first_name", "last_name"), 12).get_page(request.GET.get("page"))
    return render(request, "users/patient_list.html", {"page": page, "query": query})


@staff_required
def patient_detail(request, pk):
    patient = get_object_or_404(_visible_patients(request.user), pk=pk)
    appointments = Appointment.objects.filter(patient=patient).select_related("doctor")
    if has_role(request.user, Role.DOCTOR) and not has_role(request.user, Role.ADMIN):
        appointments = appointments.filter(doctor=request.user)
    context = {
        "patient": patient,
        "appointments": appointments[:20],
        "prescriptions": Prescription.objects.filter(appointment__in=appointments)
        .select_related("appointment__doctor")
        .prefetch_related("items__medicine"),
        "invoices": Invoice.objects.filter(appointment__patient=patient).prefetch_related("items")
        if has_role(request.user, Role.ADMIN, Role.RECEPTIONIST)
        else None,
    }
    return render(request, "users/patient_detail.html", context)


@front_desk_required
def patient_create(request):
    form = PatientForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        patient = form.save()
        messages.success(request, f"Registered {patient.get_full_name()} (username: {patient.username}).")
        return redirect(f"/appointments/book/?patient={patient.pk}")
    return render(request, "users/patient_form.html", {"form": form})


@login_required
def doctor_list(request):
    query = request.GET.get("q", "").strip()
    doctors = User.objects.filter(role=Role.DOCTOR, is_active=True).prefetch_related("availabilities")
    if query:
        doctors = doctors.filter(
            Q(first_name__icontains=query) | Q(last_name__icontains=query) | Q(specialization__icontains=query)
        )
    return render(request, "users/doctor_list.html", {"doctors": doctors, "query": query})


@role_required(Role.DOCTOR)
def availability(request):
    queryset = DoctorAvailability.objects.filter(doctor=request.user)
    formset = AvailabilityFormSet(request.POST or None, queryset=queryset)
    if request.method == "POST" and formset.is_valid():
        for obj in formset.save(commit=False):
            obj.doctor = request.user
            obj.save()
        for obj in formset.deleted_objects:
            obj.delete()
        messages.success(request, "Weekly availability saved.")
        return redirect("availability")
    return render(request, "users/availability.html", {"formset": formset})
