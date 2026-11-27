from django import forms

from .models import Invoice


class PaymentForm(forms.Form):
    payment_method = forms.ChoiceField(choices=Invoice.PaymentMethod.choices)
    discount = forms.DecimalField(min_value=0, max_digits=10, decimal_places=2, required=False, initial=0)
