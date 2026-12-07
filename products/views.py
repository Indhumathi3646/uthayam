from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import ProductForm
from .models import Product


def product_list(request):
    products = (
        Product.objects.select_related("category")
        .annotate(recipe_lines=Count("recipe__items"))
        .order_by("category__name", "name")
    )
    return render(request, "products.html", {"products": products})


def product_add(request):
    form = ProductForm(request.POST or None, initial={"is_active": True})
    if request.method == "POST" and form.is_valid():
        product = form.save()
        messages.success(request, f"{product.name} added. It now appears on the Sales page.")
        if not product.is_active:
            messages.info(request, "It is switched off, so it will not show on Sales until you activate it.")
        return redirect("products:list")
    return render(request, "form.html", {
        "form": form, "title": "Add item", "back_url": "products:list",
        "hint": "After adding, set its recipe under Recipe Management so stock reduces automatically.",
        "submit": "Save item",
    })


def product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk)
    form = ProductForm(request.POST or None, instance=product)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"{product.name} updated. New sales use the new price; old sales keep their old price.")
        return redirect("products:list")
    return render(request, "form.html", {
        "form": form, "title": f"Edit {product.name}", "back_url": "products:list",
        "hint": "Changing the price only affects sales recorded from now on.",
        "submit": "Save changes",
    })


@require_POST
def product_toggle(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.is_active = not product.is_active
    product.save(update_fields=["is_active"])
    state = "active on the Sales page" if product.is_active else "hidden from the Sales page"
    messages.success(request, f"{product.name} is now {state}.")
    return redirect("products:list")


@require_POST
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    name = product.name
    product.delete()  # past sales keep their product name and price (FK is SET_NULL)
    messages.success(request, f"{name} removed. Its past sales history is kept.")
    return redirect("products:list")
