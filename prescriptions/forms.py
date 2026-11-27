from django import forms
from django.forms import inlineformset_factory

from .models import Medicine, Prescription, PrescriptionItem


class ConsultationForm(forms.ModelForm):
    notes = forms.CharField(
        label="Clinical notes",
        required=False,
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "History, examination findings…"}),
    )

    class Meta:
        model = Prescription
        fields = ["diagnosis", "advice", "follow_up_in_days"]
        widgets = {"advice": forms.Textarea(attrs={"rows": 2, "placeholder": "Rest, diet, precautions…"})}


class PrescriptionItemForm(forms.ModelForm):
    class Meta:
        model = PrescriptionItem
        fields = ["medicine", "frequency", "duration_days", "quantity", "instructions"]
        widgets = {"instructions": forms.TextInput(attrs={"placeholder": "e.g. after food"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["medicine"].queryset = Medicine.objects.filter(is_active=True)


PrescriptionItemFormSet = inlineformset_factory(
    Prescription, PrescriptionItem, form=PrescriptionItemForm, extra=2, can_delete=True
)
