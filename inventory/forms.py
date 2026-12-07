from decimal import Decimal

from django import forms
from django.forms import inlineformset_factory

from core.forms import BootstrapMixin, date_input

from .models import Ingredient, Recipe, RecipeIngredient
from .services import UNIT_FACTORS

QTY = {"step": "0.001", "min": "0"}


class IngredientForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Ingredient
        fields = ["name", "kind", "unit", "min_stock", "cost_per_unit", "is_active"]
        widgets = {
            "min_stock": forms.NumberInput(attrs=QTY),
            "cost_per_unit": forms.NumberInput(attrs={"step": "0.0001", "min": "0"}),
        }


class IngredientCreateForm(IngredientForm):
    opening_stock = forms.DecimalField(
        required=False, min_value=Decimal("0"), max_digits=14, decimal_places=3,
        label="Opening stock (optional)", help_text="Quantity you already have, in the unit chosen above.",
        widget=forms.NumberInput(attrs=QTY),
    )

    class Meta(IngredientForm.Meta):
        fields = ["name", "kind", "unit", "opening_stock", "min_stock", "cost_per_unit", "is_active"]


class IngredientChoice(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.name} ({obj.get_unit_display()})"


class AddStockForm(BootstrapMixin, forms.Form):
    ingredient = IngredientChoice(queryset=Ingredient.objects.none())
    quantity = forms.DecimalField(min_value=Decimal("0.001"), max_digits=14, decimal_places=3, widget=forms.NumberInput(attrs=QTY))
    entered_unit = forms.ChoiceField(
        label="Unit of this quantity", required=False,
        choices=[("", "Same as the stock unit")] + [("kg", "kg"), ("g", "grams"), ("l", "litres"), ("ml", "ml")],
        help_text="Bought 5 kg of sugar but sugar is tracked in grams? Pick kg - it converts automatically.",
    )
    total_cost = forms.DecimalField(
        required=False, min_value=Decimal("0"), max_digits=12, decimal_places=2, label="Amount paid (₹)",
        help_text="Total price for this purchase. Used to keep ingredient costs accurate. Not counted as an expense in profit.",
        widget=forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
    )
    date = forms.DateField(widget=date_input())
    note = forms.CharField(required=False, max_length=200, label="Note (optional)")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["ingredient"].queryset = Ingredient.objects.filter(is_active=True).order_by("kind", "name")

    def clean(self):
        data = super().clean()
        ingredient, unit = data.get("ingredient"), data.get("entered_unit")
        if ingredient:
            unit = unit or ingredient.unit
            factor = UNIT_FACTORS.get((ingredient.unit, unit))
            if factor is None:
                self.add_error("entered_unit", f"{ingredient.name} is tracked in {ingredient.get_unit_display()}; you cannot enter it in {unit}.")
            elif data.get("quantity") is not None:
                data["stock_quantity"] = data["quantity"] * factor
        return data


class UpdateStockForm(BootstrapMixin, forms.Form):
    new_quantity = forms.DecimalField(
        label="Actual quantity in stock now", min_value=Decimal("0"), max_digits=14, decimal_places=3,
        widget=forms.NumberInput(attrs=QTY),
    )
    date = forms.DateField(widget=date_input())
    note = forms.CharField(required=False, max_length=200, label="Note (optional)")


class RemoveStockForm(BootstrapMixin, forms.Form):
    quantity = forms.DecimalField(min_value=Decimal("0.001"), max_digits=14, decimal_places=3, widget=forms.NumberInput(attrs=QTY))
    date = forms.DateField(widget=date_input())
    note = forms.CharField(required=False, max_length=200, label="Reason (optional)")


class WastageForm(BootstrapMixin, forms.Form):
    quantity = forms.DecimalField(min_value=Decimal("0.001"), max_digits=14, decimal_places=3, widget=forms.NumberInput(attrs=QTY))
    reason = forms.CharField(required=False, max_length=200, help_text="Spoiled, spilled, expired, burnt...")
    date = forms.DateField(widget=date_input())


class RecipeLineForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = RecipeIngredient
        fields = ["ingredient", "quantity"]
        widgets = {"quantity": forms.NumberInput(attrs=QTY)}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["ingredient"] = IngredientChoice(
            queryset=Ingredient.objects.filter(is_active=True).order_by("kind", "name"),
            empty_label="- choose stock item -",
        )
        self.fields["ingredient"].widget.attrs["class"] = "form-select"
        # Let an inactive ingredient already in the recipe stay visible
        if self.instance.pk:
            self.fields["ingredient"].queryset = Ingredient.objects.filter(pk=self.instance.ingredient_id) | self.fields["ingredient"].queryset


RecipeFormSet = inlineformset_factory(
    Recipe, RecipeIngredient, form=RecipeLineForm, extra=5, can_delete=True,
)
