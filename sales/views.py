from datetime import date as date_cls, datetime, time
from decimal import Decimal

from django.contrib import messages
from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from inventory.services import InsufficientStock, max_servings
from products.models import Product

from core.templatetags.cafe_tags import inr

from .models import SaleItem
from .services import record_sale, remove_sale_item


def sales_page(request):
    products = list(
        Product.objects.filter(is_active=True)
        .select_related("category", "recipe")
        .prefetch_related("recipe__items__ingredient__stock")
        .order_by("category__name", "name")
    )
    for p in products:
        p.servings = max_servings(p)           # None = no recipe configured
        p.has_recipe = p.servings is not None
    today = timezone.localdate()
    todays = SaleItem.objects.filter(sale__created_at__date=today).select_related("sale").order_by("-sale__created_at", "-id")
    totals = todays.aggregate(revenue=Sum("total"), qty=Sum("quantity"))
    return render(request, "sales.html", {
        "products": products,
        "categories": sorted({p.category.name for p in products if p.category}),
        "today": today,
        "todays": todays[:30],
        "today_count": todays.count(),
        "today_revenue": totals["revenue"] or Decimal("0"),
        "today_qty": totals["qty"] or 0,
    })


@require_POST
def add_sale(request):
    product = get_object_or_404(Product, pk=request.POST.get("product_id"), is_active=True)
    try:
        quantity = int(request.POST.get("quantity", "1"))
    except ValueError:
        quantity = 0
    if not 1 <= quantity <= 1000:
        messages.error(request, "Enter a quantity between 1 and 1000.")
        return redirect("sales:index")

    when = timezone.now()
    raw_date = request.POST.get("sale_date", "")
    if raw_date:
        try:
            chosen = date_cls.fromisoformat(raw_date)
        except ValueError:
            chosen = None
        if chosen and chosen > timezone.localdate():
            messages.error(request, "Sale date cannot be in the future.")
            return redirect("sales:index")
        if chosen and chosen != timezone.localdate():
            when = timezone.make_aware(datetime.combine(chosen, timezone.localtime().time()))

    try:
        item = record_sale(product, quantity, when)
    except InsufficientStock as exc:
        messages.error(request, f"Sale not saved. {exc}")
        return redirect("sales:index")

    msg = f"{quantity} × {product.name} @ {inr(item.unit_price)} = {inr(item.total)} saved."
    messages.success(request, msg)
    if not item.stock_transactions.exists():
        messages.warning(request, f"{product.name} has no recipe, so stock was not reduced. Set it up under Recipe Management.")
    return redirect("sales:index")


@require_POST
def undo_sale(request, pk):
    item = get_object_or_404(SaleItem, pk=pk)
    label = f"{item.quantity} × {item.product_name}"
    remove_sale_item(item)
    messages.success(request, f"Removed {label}. Stock was returned.")
    return redirect(request.POST.get("next") or "sales:index")
