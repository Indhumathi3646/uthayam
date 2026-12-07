from datetime import date as date_cls
from decimal import Decimal

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, DecimalField, ExpressionWrapper, F, Prefetch, Q, Sum
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from expenses.models import Expense
from products.models import Product

from . import services
from .forms import (
    AddStockForm, IngredientCreateForm, IngredientForm, RecipeFormSet,
    RemoveStockForm, UpdateStockForm, WastageForm,
)
from .models import Ingredient, Recipe, StockTransaction, Stock


def _stock_rows(kind="", q=""):
    added_q = Q(transactions__tx_type=StockTransaction.PURCHASE) | Q(
        transactions__tx_type=StockTransaction.ADJUST, transactions__quantity__gt=0
    )
    qs = Ingredient.objects.filter(is_active=True).select_related("stock").annotate(
        added=Sum("transactions__quantity", filter=added_q)
    )
    if kind in (Ingredient.RAW, Ingredient.FINISHED):
        qs = qs.filter(kind=kind)
    if q:
        qs = qs.filter(name__icontains=q)
    rows = []
    for ing in qs.order_by("kind", "name"):
        stock = ing.stock
        added = ing.added or Decimal("0")
        rows.append({
            "ing": ing, "stock": stock, "added": added,
            "used": added - stock.quantity, "status": stock.status,
        })
    return rows


def stock_list(request):
    kind = request.GET.get("kind", "")
    q = request.GET.get("q", "").strip()
    rows = _stock_rows(kind, q)
    all_stocks = Stock.objects.filter(ingredient__is_active=True).select_related("ingredient")
    value = sum((s.quantity * s.ingredient.cost_per_unit for s in all_stocks), Decimal("0"))
    context = {
        "rows": rows, "kind": kind, "q": q,
        "alerts": services.alert_stocks(),
        "total_items": all_stocks.count(),
        "value": value,
        "inactive": Ingredient.objects.filter(is_active=False).count(),
    }
    return render(request, "stock.html", context)


def ingredient_add(request):
    form = IngredientCreateForm(request.POST or None, initial={"is_active": True, "unit": "g"})
    if request.method == "POST" and form.is_valid():
        opening = form.cleaned_data.pop("opening_stock", None)
        ingredient = form.save()
        if opening:
            services.add_stock(ingredient, opening, note="Opening stock")
        messages.success(request, f"{ingredient.name} added to stock.")
        return redirect("inventory:stock")
    return render(request, "form.html", {
        "form": form, "title": "Add stock item", "back_url": "inventory:stock", "submit": "Save item",
        "hint": "Raw materials (milk, sugar) are used through recipes. Finished items (samosa, puffs) are counted in pieces.",
    })


def ingredient_edit(request, pk):
    ingredient = get_object_or_404(Ingredient, pk=pk)
    form = IngredientForm(request.POST or None, instance=ingredient)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"{ingredient.name} updated.")
        return redirect("inventory:stock")
    return render(request, "form.html", {
        "form": form, "title": f"Edit {ingredient.name}", "back_url": "inventory:stock", "submit": "Save changes",
        "hint": "Changing the unit does not convert existing stock - update the quantity afterwards if you change it.",
    })


@require_POST
def ingredient_delete(request, pk):
    ingredient = get_object_or_404(Ingredient, pk=pk)
    try:
        ingredient.delete()
        messages.success(request, f"{ingredient.name} deleted.")
    except ProtectedError:
        ingredient.is_active = False
        ingredient.save(update_fields=["is_active"])
        messages.warning(request, f"{ingredient.name} is used in a recipe, so it was hidden instead of deleted. Remove it from the recipe to delete it.")
    return redirect("inventory:stock")


def add_stock(request):
    initial = {"date": timezone.localdate()}
    if request.GET.get("ingredient"):
        initial["ingredient"] = request.GET["ingredient"]
    form = AddStockForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        ingredient = d["ingredient"]
        qty = d["stock_quantity"]
        cost = d.get("total_cost")
        services.add_stock(ingredient, qty, total_cost=cost, date=d["date"], note=d["note"])
        if cost:
            Expense.objects.create(
                name=f"Stock purchase: {ingredient.name}", amount=cost, category=Expense.INVENTORY,
                date=d["date"], description="Recorded automatically from Add Stock. Not counted in profit (cost is taken when used).",
            )
        messages.success(request, f"Added {qty.normalize():f} {ingredient.unit} of {ingredient.name}.")
        return redirect("inventory:stock")
    return render(request, "form.html", {
        "form": form, "title": "Add stock (new purchase)", "back_url": "inventory:stock", "submit": "Add stock",
        "hint": "Stock purchases are not treated as running costs. Profit uses the cost of what is actually used in sales.",
    })


def update_stock(request, pk):
    ingredient = get_object_or_404(Ingredient, pk=pk)
    form = UpdateStockForm(request.POST or None, initial={"date": timezone.localdate(), "new_quantity": ingredient.stock.quantity.normalize()})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        tx = services.set_stock(ingredient, d["new_quantity"], date=d["date"], note=d["note"])
        messages.success(request, f"{ingredient.name} stock set to {d['new_quantity'].normalize():f} {ingredient.unit}." if tx else "Stock already matches - nothing changed.")
        return redirect("inventory:stock")
    return render(request, "form.html", {
        "form": form, "title": f"Update stock: {ingredient.name}", "back_url": "inventory:stock", "submit": "Update stock",
        "hint": f"Use this after counting. Currently the app shows {ingredient.stock.quantity.normalize():f} {ingredient.unit}.",
    })


def remove_stock(request, pk):
    ingredient = get_object_or_404(Ingredient, pk=pk)
    form = RemoveStockForm(request.POST or None, initial={"date": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            services.remove_stock(ingredient, d["quantity"], date=d["date"], note=d["note"])
        except services.InsufficientStock as exc:
            form.add_error("quantity", str(exc))
        else:
            messages.success(request, f"Removed {d['quantity'].normalize():f} {ingredient.unit} of {ingredient.name}.")
            return redirect("inventory:stock")
    return render(request, "form.html", {
        "form": form, "title": f"Remove stock: {ingredient.name}", "back_url": "inventory:stock", "submit": "Remove stock",
        "hint": f"Available: {ingredient.stock.quantity.normalize():f} {ingredient.unit}. For spoiled or spilled stock use Record wastage instead.",
    })


def wastage(request, pk):
    ingredient = get_object_or_404(Ingredient, pk=pk)
    form = WastageForm(request.POST or None, initial={"date": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            waste = services.record_wastage(ingredient, d["quantity"], reason=d["reason"], date=d["date"])
        except services.InsufficientStock as exc:
            form.add_error("quantity", str(exc))
        else:
            messages.success(request, f"Wastage recorded: {d['quantity'].normalize():f} {ingredient.unit} of {ingredient.name} (cost lost ₹{waste.cost}).")
            return redirect("inventory:stock")
    return render(request, "form.html", {
        "form": form, "title": f"Record wastage: {ingredient.name}", "back_url": "inventory:stock", "submit": "Record wastage",
        "hint": f"Available: {ingredient.stock.quantity.normalize():f} {ingredient.unit}. The cost of wasted stock is counted as a loss in Profit & Loss.",
    })


def stock_history(request):
    qs = StockTransaction.objects.select_related("ingredient")
    ingredient_id = request.GET.get("ingredient", "")
    tx_type = request.GET.get("type", "")
    start, end = request.GET.get("start", ""), request.GET.get("end", "")
    if ingredient_id.isdigit():
        qs = qs.filter(ingredient_id=int(ingredient_id))
    if tx_type:
        qs = qs.filter(tx_type=tx_type)
    try:
        if start:
            qs = qs.filter(date__gte=date_cls.fromisoformat(start))
        if end:
            qs = qs.filter(date__lte=date_cls.fromisoformat(end))
    except ValueError:
        messages.error(request, "Please use valid dates.")
    page = Paginator(qs, 40).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "stock_history.html", {
        "page": page, "ingredients": Ingredient.objects.order_by("name"),
        "types": StockTransaction.TYPE_CHOICES,
        "f": {"ingredient": ingredient_id, "type": tx_type, "start": start, "end": end},
        "query": params.urlencode(),
    })


# ---------------- recipes ----------------
def recipe_list(request):
    products = (
        Product.objects.select_related("category", "recipe")
        .prefetch_related("recipe__items__ingredient")
        .order_by("category__name", "name")
    )
    rows = []
    for product in products:
        lines = services.recipe_lines(product)
        cost = sum((l.quantity * l.ingredient.cost_per_unit for l in lines), Decimal("0"))
        rows.append({
            "product": product, "lines": lines, "cost": cost,
            "margin": product.price - cost if lines else None,
        })
    return render(request, "recipes.html", {"rows": rows})


def recipe_edit(request, product_id):
    product = get_object_or_404(Product, pk=product_id)
    recipe, _ = Recipe.objects.get_or_create(product=product)
    formset = RecipeFormSet(request.POST or None, instance=recipe)
    if request.method == "POST" and formset.is_valid():
        formset.save()
        if recipe.items.exists():
            messages.success(request, f"Recipe saved. Each {product.name} sold will now reduce stock automatically.")
        else:
            recipe.delete()
            messages.info(request, f"Recipe cleared. Selling {product.name} will not change stock.")
        return redirect("inventory:recipes")
    return render(request, "recipe_edit.html", {"product": product, "formset": formset})
