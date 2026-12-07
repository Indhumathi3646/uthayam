"""Profit & loss maths. Every number comes straight from the SQLite records.

Total sales            = sum of sale totals
Cost of goods sold     = cost of stock consumed by those sales (fixed at sale time)
Gross profit           = sales - cost of goods sold
Operating expenses     = rent, electricity, other (stock purchases are NOT included)
Wastage                = cost of stock thrown away
Net profit / loss      = gross profit - operating expenses - wastage
"""
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from expenses.models import Expense
from inventory.models import StockTransaction, Wastage
from sales.models import SaleItem

ZERO = Decimal("0")
CENT = Decimal("0.01")


def money(value):
    return (value or ZERO).quantize(CENT)


def week_bounds(day):
    start = day - timedelta(days=day.weekday())  # Monday
    return start, start + timedelta(days=6)       # Sunday


def month_bounds(day):
    start = day.replace(day=1)
    nxt = (start + timedelta(days=32)).replace(day=1)
    return start, nxt - timedelta(days=1)


def resolve_period(period, ref=None, start=None, end=None):
    """Return (start, end, label) for day / week / month / custom."""
    ref = ref or timezone.localdate()
    if period == "week":
        s, e = week_bounds(ref)
        return s, e, f"Week {s:%d %b} - {e:%d %b %Y} (Mon-Sun)"
    if period == "month":
        s, e = month_bounds(ref)
        return s, e, f"{s:%B %Y}"
    if period == "custom" and start and end:
        if start > end:
            start, end = end, start
        return start, end, f"{start:%d %b %Y} to {end:%d %b %Y}"
    return ref, ref, f"{ref:%A, %d %B %Y}"


def _items(start, end):
    return SaleItem.objects.filter(sale__created_at__date__range=(start, end))


def summary(start, end):
    agg = _items(start, end).aggregate(revenue=Sum("total"), qty=Sum("quantity"), cogs=Sum("cost"))
    revenue, cogs = money(agg["revenue"]), money(agg["cogs"])
    operating = money(Expense.operating().filter(date__range=(start, end)).aggregate(t=Sum("amount"))["t"])
    purchases = money(Expense.objects.filter(category__in=Expense.INVENTORY_CATEGORIES, date__range=(start, end)).aggregate(t=Sum("amount"))["t"])
    wastage = money(Wastage.objects.filter(date__range=(start, end)).aggregate(t=Sum("cost"))["t"])
    gross = revenue - cogs
    net = gross - operating - wastage
    return {
        "start": start, "end": end,
        "revenue": revenue, "qty": agg["qty"] or 0, "cogs": cogs, "gross": gross,
        "operating": operating, "wastage": wastage, "net": net,
        "purchases": purchases,  # shown for information only, never subtracted
        "total_expenses": operating + purchases,
    }


def operating_by_category(start, end):
    labels = dict(Expense.CATEGORY_CHOICES)
    rows = (
        Expense.operating().filter(date__range=(start, end))
        .values("category").annotate(total=Sum("amount")).order_by("-total")
    )
    return [{"label": labels.get(r["category"], r["category"]), "total": money(r["total"])} for r in rows]


def item_summary(start, end):
    rows = (
        _items(start, end).values("product_name")
        .annotate(qty=Sum("quantity"), revenue=Sum("total"), cogs=Sum("cost"))
        .order_by("-qty", "product_name")
    )
    return [
        {"name": r["product_name"], "qty": r["qty"], "revenue": money(r["revenue"]),
         "cogs": money(r["cogs"]), "profit": money(r["revenue"]) - money(r["cogs"])}
        for r in rows
    ]


def daily_series(start, end):
    """One row per calendar day in the range, zeros included."""
    sales = {
        r["d"]: r for r in _items(start, end)
        .annotate(d=TruncDate("sale__created_at")).values("d")
        .annotate(revenue=Sum("total"), qty=Sum("quantity"), cogs=Sum("cost"))
    }
    spend = {
        r["date"]: r["t"] for r in Expense.operating().filter(date__range=(start, end))
        .values("date").annotate(t=Sum("amount"))
    }
    waste = {
        r["date"]: r["t"] for r in Wastage.objects.filter(date__range=(start, end))
        .values("date").annotate(t=Sum("cost"))
    }
    out, day = [], start
    while day <= end:
        s = sales.get(day)
        revenue = money(s["revenue"]) if s else ZERO
        cogs = money(s["cogs"]) if s else ZERO
        operating, wasted = money(spend.get(day)), money(waste.get(day))
        out.append({
            "date": day, "revenue": revenue, "qty": (s["qty"] if s else 0), "cogs": cogs,
            "operating": operating, "wastage": wasted,
            "net": revenue - cogs - operating - wasted,
        })
        day += timedelta(days=1)
    return out


def stock_usage(start, end):
    cost_expr = ExpressionWrapper(F("quantity") * F("unit_cost"), output_field=DecimalField(max_digits=24, decimal_places=6))
    rows = (
        StockTransaction.objects.filter(
            tx_type__in=[StockTransaction.USAGE, StockTransaction.REVERSAL], date__range=(start, end)
        ).values("ingredient__name", "ingredient__unit")
        .annotate(qty=Sum("quantity"), cost=Sum(cost_expr)).order_by("ingredient__name")
    )
    out = []
    for r in rows:
        qty = -(r["qty"] or ZERO)
        if qty == 0:
            continue
        out.append({"name": r["ingredient__name"], "unit": r["ingredient__unit"], "qty": qty, "cost": money(-(r["cost"] or ZERO))})
    return sorted(out, key=lambda r: -r["cost"])


def top_items(start, end, limit=5):
    return item_summary(start, end)[:limit]


def chart_payload(series, label_fmt="%d %b"):
    return {
        "labels": [r["date"].strftime(label_fmt) for r in series],
        "revenue": [float(r["revenue"]) for r in series],
        "net": [float(r["net"]) for r in series],
        "qty": [r["qty"] for r in series],
    }
