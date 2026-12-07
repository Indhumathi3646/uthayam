from django import forms

from core.forms import BootstrapMixin

from .models import Product, ProductCategory


class ProductForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Product
        fields = ["name", "category", "price", "is_active"]
        widgets = {"price": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"})}


class ProductCategoryForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = ProductCategory
        fields = ["name"]
