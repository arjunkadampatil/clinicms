from rest_framework import serializers

from appointments.models import Appointment
from users.forms import PatientForm
from users.models import Role, User


class PersonSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="display_name", read_only=True)

    class Meta:
        model = User
        fields = ["id", "name"]


class DoctorSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="display_name", read_only=True)

    class Meta:
        model = User
        fields = ["id", "name", "specialization", "consultation_fee"]


class PatientSerializer(serializers.ModelSerializer):
    age = serializers.IntegerField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "phone",
            "date_of_birth",
            "age",
            "gender",
            "blood_group",
            "address",
            "date_joined",
        ]
        read_only_fields = ["username", "date_joined"]
        extra_kwargs = {"first_name": {"required": True}, "last_name": {"required": True}}

    def create(self, validated_data):
        form = PatientForm(data=validated_data)
        if not form.is_valid():
            raise serializers.ValidationError(form.errors)
        return form.save()


class AppointmentSerializer(serializers.ModelSerializer):
    patient = PersonSerializer(read_only=True)
    doctor = PersonSerializer(read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Appointment
        fields = [
            "id",
            "patient",
            "doctor",
            "start",
            "end",
            "appointment_type",
            "reason",
            "status",
            "status_display",
            "notes",
            "created_at",
        ]


class AppointmentCreateSerializer(serializers.Serializer):
    doctor = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(role=Role.DOCTOR, is_active=True))
    patient = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=Role.PATIENT),
        required=False,
        help_text="Required for admin/receptionist bookings. Patients always book for themselves.",
    )
    start = serializers.DateTimeField(help_text="Must match a free slot from /api/doctors/{id}/slots/.")
    appointment_type = serializers.ChoiceField(choices=Appointment.Type.choices, default=Appointment.Type.CONSULTATION)
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class CompleteSerializer(serializers.Serializer):
    notes = serializers.CharField(required=False, allow_blank=True)


class SlotSerializer(serializers.Serializer):
    start = serializers.DateTimeField()
    label = serializers.CharField()
