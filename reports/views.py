from datetime import date as date_cls

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render
from django.utils import timezone

from sales.models import SaleItem

from . import services as svc

PERIODS = [("day", "Day"), ("week", "Week (Mon-Sun)"), ("month", "Month"), ("custom", "Custom range")]


def _parse_date(text):
    try:
        return date_cls.fromisoformat(text) if text else None
    except ValueError:
        return None


def profit_loss(request):
    today = timezone.localdate()
    period = request.GET.get("period", "month")
    if period not in ("day", "week", "month", "custom"):
        period = "month"
    ref = _parse_date(request.GET.get("date")) or today
    start, end = _parse_date(request.GET.get("start")), _parse_date(request.GET.get("end"))
    if period == "custom" and not (start and end):
        if request.GET.get("start") or request.GET.get("end"):
            messages.error(request, "Choose both a start and an end date.")
        period = "month"
    s, e, label = svc.resolve_period(period, ref, start, end)

    series = svc.daily_series(s, e)
    week_s, week_e = svc.week_bounds(today)
    month_s, month_e = svc.month_bounds(today)
    context = {
        "period": period, "label": label, "ref": ref, "start": s, "end": e,
        "sel": svc.summary(s, e),
        "operating_rows": svc.operating_by_category(s, e),
        "items": svc.item_summary(s, e),
        "today_sum": svc.summary(today, today),
        "week_sum": svc.summary(week_s, week_e),
        "month_sum": svc.summary(month_s, month_e),
        "chart_data": svc.chart_payload(series),
        "periods": PERIODS,
    }
    context["snapshots"] = [
        ("Today", context["today_sum"]), ("This week", context["week_sum"]), ("This month", context["month_sum"]),
    ]
    return render(request, "profit_loss.html", context)


def reports(request):
    today = timezone.localdate()
    period = request.GET.get("period", "day")
    if period not in ("day", "week", "month", "custom"):
        period = "day"
    ref = _parse_date(request.GET.get("date")) or today
    start, end = _parse_date(request.GET.get("start")), _parse_date(request.GET.get("end"))
    if period == "custom" and not (start and end):
        if request.GET.get("start") or request.GET.get("end"):
            messages.error(request, "Choose both a start and an end date.")
        period = "day"
    s, e, label = svc.resolve_period(period, ref, start, end)

    items = svc.item_summary(s, e)
    series = svc.daily_series(s, e)
    q = request.GET.get("q", "").strip()
    product = request.GET.get("product", "")

    entries = SaleItem.objects.filter(sale__created_at__date__range=(s, e)).select_related("sale")
    if q:
        entries = entries.filter(product_name__icontains=q)
    if product:
        entries = entries.filter(product_name=product)
    entries = entries.order_by("-sale__created_at", "-id")
    page = Paginator(entries, 50).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)

    # date-wise table honours the same product/search filters
    datewise = [r for r in series if r["qty"] or r["operating"] or r["wastage"]]
    if q or product:
        datewise = _filtered_datewise(s, e, q, product)

    context = {
        "period": period, "label": label, "ref": ref, "start": s, "end": e,
        "sel": svc.summary(s, e),
        "items": items,
        "top_item": items[0] if items else None,
        "usage": svc.stock_usage(s, e),
        "datewise": list(reversed(datewise)),
        "page": page, "query": params.urlencode(),
        "q": q, "product": product,
        "product_names": sorted({r["name"] for r in svc.item_summary(date_cls(2000, 1, 1), today)}),
        "chart_data": svc.chart_payload(series),
        "periods": PERIODS,
    }
    return render(request, "reports.html", context)


def _filtered_datewise(start, end, q, product):
    from django.db.models import Sum
    from django.db.models.functions import TruncDate

    qs = SaleItem.objects.filter(sale__created_at__date__range=(start, end))
    if q:
        qs = qs.filter(product_name__icontains=q)
    if product:
        qs = qs.filter(product_name=product)
    rows = (
        qs.annotate(d=TruncDate("sale__created_at")).values("d")
        .annotate(revenue=Sum("total"), qty=Sum("quantity"), cogs=Sum("cost")).order_by("d")
    )
    return [{
        "date": r["d"], "qty": r["qty"], "revenue": svc.money(r["revenue"]), "cogs": svc.money(r["cogs"]),
        "operating": svc.ZERO, "wastage": svc.ZERO, "net": svc.money(r["revenue"]) - svc.money(r["cogs"]),
        "filtered": True,
    } for r in rows]
