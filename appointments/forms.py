from django import forms
from django.forms import modelformset_factory

from users.models import Role, User

from .models import Appointment, DoctorAvailability


class BookingForm(forms.Form):
    patient = forms.ModelChoiceField(queryset=User.objects.filter(role=Role.PATIENT), required=False)
    doctor = forms.ModelChoiceField(queryset=User.objects.filter(role=Role.DOCTOR, is_active=True))
    date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    slot = forms.DateTimeField(widget=forms.HiddenInput, error_messages={"required": "Please pick a time slot."})
    appointment_type = forms.ChoiceField(choices=Appointment.Type.choices, initial=Appointment.Type.CONSULTATION)
    reason = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Symptoms or reason for visit"}), required=False
    )

    def __init__(self, *args, for_front_desk=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.for_front_desk = for_front_desk
        if for_front_desk:
            self.fields["patient"].required = True
        else:
            del self.fields["patient"]


class AvailabilityForm(forms.ModelForm):
    class Meta:
        model = DoctorAvailability
        fields = ["weekday", "start_time", "end_time", "slot_minutes"]
        widgets = {
            "start_time": forms.TimeInput(attrs={"type": "time"}),
            "end_time": forms.TimeInput(attrs={"type": "time"}),
        }

    def clean(self):
        data = super().clean()
        if data.get("start_time") and data.get("end_time") and data["start_time"] >= data["end_time"]:
            raise forms.ValidationError("End time must be after start time.")
        return data


AvailabilityFormSet = modelformset_factory(DoctorAvailability, form=AvailabilityForm, extra=1, can_delete=True)
