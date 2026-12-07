from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.db.models import Count
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from expenses.models import Expense
from inventory.models import Ingredient, Recipe, Stock, StockTransaction, Wastage
from inventory.services import alert_stocks
from products.forms import ProductCategoryForm
from products.models import Product, ProductCategory
from reports import services as svc
from sales.models import Sale, SaleItem


def dashboard(request):
    today = timezone.localdate()
    week_s, week_e = svc.week_bounds(today)
    month_s, month_e = svc.month_bounds(today)

    today_sum = svc.summary(today, today)
    week_sum = svc.summary(week_s, week_e)
    month_sum = svc.summary(month_s, month_e)

    week_series = svc.daily_series(week_s, week_e)
    month_series = svc.daily_series(month_s, month_e)

    stocks = list(Stock.objects.filter(ingredient__is_active=True).select_related("ingredient"))
    alerts = alert_stocks()
    stock_value = sum((s.quantity * s.ingredient.cost_per_unit for s in stocks), Decimal("0"))

    context = {
        "today_sum": today_sum, "week_sum": week_sum, "month_sum": month_sum,
        "week_label": f"{week_s:%d %b} - {week_e:%d %b}",
        "month_label": f"{today:%B %Y}",
        "alerts": alerts,
        "top_items": svc.top_items(month_s, month_e, 5),
        "recent": SaleItem.objects.select_related("sale").order_by("-sale__created_at", "-id")[:8],
        "stock_total": len(stocks),
        "stock_low": sum(1 for s in stocks if s.status == "low"),
        "stock_out": sum(1 for s in stocks if s.status == "out"),
        "stock_value": stock_value,
        "week_chart": svc.chart_payload(week_series, "%a %d"),
        "month_chart": svc.chart_payload(month_series, "%d"),
    }
    return render(request, "dashboard.html", context)


def settings_page(request):
    form = ProductCategoryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        category = form.save()
        messages.success(request, f"Category '{category.name}' added.")
        return redirect("core:settings")
    categories = ProductCategory.objects.annotate(count=Count("products"))
    db_path = Path(settings.DATABASES["default"]["NAME"])
    return render(request, "settings.html", {
        "form": form, "categories": categories,
        "db_size_kb": round(db_path.stat().st_size / 1024) if db_path.exists() else 0,
        "counts": {
            "products": Product.objects.count(),
            "ingredients": Ingredient.objects.count(),
            "sales": SaleItem.objects.count(),
        },
    })


@require_POST
def category_delete(request, pk):
    category = get_object_or_404(ProductCategory, pk=pk)
    name = category.name
    category.delete()  # products stay, just uncategorised
    messages.success(request, f"Category '{name}' deleted. Its items were kept.")
    return redirect("core:settings")


def backup_database(request):
    """Download a copy of the SQLite database file."""
    path = Path(settings.DATABASES["default"]["NAME"])
    response = HttpResponse(path.read_bytes(), content_type="application/octet-stream")
    response["Content-Disposition"] = f'attachment; filename="uthayam_cafe_backup_{timezone.localdate():%Y-%m-%d}.sqlite3"'
    return response


@require_POST
@transaction.atomic
def reset_data(request):
    """Start fresh: clear test/old accounts, optionally everything."""
    if request.POST.get("confirm", "").strip().upper() != "RESET":
        messages.error(request, "Nothing was deleted. Type RESET in the box to confirm.")
        return redirect("core:settings")

    scope = request.POST.get("scope", "accounts")
    Sale.objects.all().delete()            # sale items go with it
    Expense.objects.all().delete()
    Wastage.objects.all().delete()
    StockTransaction.objects.all().delete()

    if scope == "everything":
        Product.objects.all().delete()     # recipes go with products
        Ingredient.objects.all().delete()  # stock goes with ingredients
        ProductCategory.objects.all().delete()
        messages.success(request, "Everything was cleared. Add your categories, items, stock and recipes from scratch.")
    else:
        today = timezone.localdate()
        if request.POST.get("zero_stock"):
            Stock.objects.update(quantity=0)
            note = "Stock set to zero"
        else:
            note = "Opening stock (start fresh)"
            for stock in Stock.objects.select_related("ingredient").filter(quantity__gt=0):
                StockTransaction.objects.create(
                    ingredient=stock.ingredient, tx_type=StockTransaction.PURCHASE, quantity=stock.quantity,
                    unit_cost=stock.ingredient.cost_per_unit, date=today, note=note,
                )
        messages.success(request, "Sales, expenses, wastage and stock history were cleared. Items, recipes and prices were kept.")
    return redirect("core:settings")
