from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from appointments.models import Appointment
from appointments.services import (
    BookingError,
    TransitionError,
    available_slots,
    book_appointment,
    transition,
)
from appointments.views import visible_appointments
from users.models import Role, User
from users.permissions import has_role

from .permissions import IsClinicStaff
from .serializers import (
    AppointmentCreateSerializer,
    AppointmentSerializer,
    CompleteSerializer,
    DoctorSerializer,
    PatientSerializer,
    SlotSerializer,
)


@extend_schema(tags=["Appointments"])
@extend_schema_view(
    list=extend_schema(
        summary="List appointments visible to the caller",
        parameters=[
            OpenApiParameter("status", str, enum=Appointment.Status.values),
            OpenApiParameter("date", OpenApiTypes.DATE),
            OpenApiParameter("doctor", int),
        ],
    ),
    retrieve=extend_schema(summary="Get one appointment"),
)
class AppointmentViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = AppointmentSerializer

    def get_queryset(self):
        qs = visible_appointments(self.request.user).order_by("-start")
        params = self.request.query_params
        if params.get("status") in Appointment.Status.values:
            qs = qs.filter(status=params["status"])
        day = parse_date(params.get("date", "") or "")
        if day:
            qs = qs.filter(start__date=day)
        if params.get("doctor", "").isdigit():
            qs = qs.filter(doctor_id=params["doctor"])
        return qs

    @extend_schema(
        summary="Book an appointment",
        request=AppointmentCreateSerializer,
        responses={201: AppointmentSerializer, 409: OpenApiTypes.OBJECT},
    )
    def create(self, request):
        user = request.user
        payload = AppointmentCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        if has_role(user, Role.ADMIN, Role.RECEPTIONIST):
            patient = data.get("patient")
            if patient is None:
                raise ValidationError({"patient": "This field is required for staff bookings."})
        elif has_role(user, Role.PATIENT):
            patient = user
        else:
            raise PermissionDenied("Doctors cannot book appointments.")
        try:
            appointment = book_appointment(
                patient=patient,
                doctor=data["doctor"],
                start=data["start"],
                booked_by=user,
                appointment_type=data["appointment_type"],
                reason=data["reason"],
            )
        except BookingError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(AppointmentSerializer(appointment).data, status=status.HTTP_201_CREATED)

    def _move(self, request, new_status):
        appointment = self.get_object()
        try:
            transition(appointment, new_status, request.user)
        except TransitionError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(AppointmentSerializer(appointment).data)

    @extend_schema(summary="Check the patient in (front desk)", request=None)
    @action(detail=True, methods=["post"], url_path="check-in")
    def check_in(self, request, pk=None):
        return self._move(request, Appointment.Status.CHECKED_IN)

    @extend_schema(summary="Cancel an appointment", request=None)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self._move(request, Appointment.Status.CANCELLED)

    @extend_schema(
        summary="Complete a consultation (doctor) and generate its invoice",
        request=CompleteSerializer,
    )
    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        appointment = self.get_object()
        body = CompleteSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        if "notes" in body.validated_data and appointment.doctor_id == request.user.pk:
            appointment.notes = body.validated_data["notes"]
            appointment.save(update_fields=["notes"])
        return self._move(request, Appointment.Status.COMPLETED)


@extend_schema(tags=["Patients"])
@extend_schema_view(
    list=extend_schema(summary="List patients (staff)", parameters=[OpenApiParameter("q", str)]),
    retrieve=extend_schema(summary="Get a patient (staff)"),
    create=extend_schema(summary="Register a walk-in patient (front desk)"),
    update=extend_schema(summary="Update a patient (front desk)"),
    partial_update=extend_schema(summary="Partially update a patient (front desk)"),
)
class PatientViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = PatientSerializer
    permission_classes = [IsAuthenticated, IsClinicStaff]

    def get_queryset(self):
        qs = User.objects.filter(role=Role.PATIENT).order_by("first_name", "last_name")
        user = self.request.user
        if not has_role(user, Role.ADMIN, Role.RECEPTIONIST):
            qs = qs.filter(appointments_as_patient__doctor=user).distinct()
        query = self.request.query_params.get("q")
        if query:
            qs = qs.filter(Q(first_name__icontains=query) | Q(last_name__icontains=query) | Q(phone__icontains=query))
        return qs

    @extend_schema(summary="The signed-in patient's own profile", responses=PatientSerializer)
    @action(detail=False, methods=["get"], permission_classes=[IsAuthenticated])
    def me(self, request):
        if not has_role(request.user, Role.PATIENT):
            raise PermissionDenied("Only patients have a patient profile.")
        return Response(PatientSerializer(request.user).data)


@extend_schema(tags=["Doctors"])
@extend_schema_view(
    list=extend_schema(summary="List active doctors"),
    retrieve=extend_schema(summary="Get a doctor"),
)
class DoctorViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = DoctorSerializer
    queryset = User.objects.filter(role=Role.DOCTOR, is_active=True).order_by("first_name")
    pagination_class = None

    @extend_schema(
        summary="Free slots for a doctor on a date",
        parameters=[OpenApiParameter("date", OpenApiTypes.DATE, required=True)],
        responses=SlotSerializer(many=True),
    )
    @action(detail=True, methods=["get"])
    def slots(self, request, pk=None):
        doctor = self.get_object()
        day = parse_date(request.query_params.get("date", "") or "")
        if not day:
            raise ValidationError({"date": "Use YYYY-MM-DD."})
        data = [
            {"start": slot, "label": timezone.localtime(slot).strftime("%I:%M %p").lstrip("0")}
            for slot in available_slots(doctor, day)
        ]
        return Response(SlotSerializer(data, many=True).data)
