from django import forms

from core.forms import BootstrapMixin, date_input

from .models import Expense


class ExpenseForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["name", "amount", "category", "date", "description"]
        widgets = {
            "date": date_input(),
            "amount": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
        }
