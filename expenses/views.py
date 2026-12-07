from datetime import date as date_cls
from decimal import Decimal

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.templatetags.cafe_tags import inr

from .forms import ExpenseForm
from .models import Expense


def expense_list(request):
    qs = Expense.objects.all()
    start, end = request.GET.get("start", ""), request.GET.get("end", "")
    category = request.GET.get("category", "")
    q = request.GET.get("q", "").strip()
    try:
        if start:
            qs = qs.filter(date__gte=date_cls.fromisoformat(start))
        if end:
            qs = qs.filter(date__lte=date_cls.fromisoformat(end))
    except ValueError:
        messages.error(request, "Please use valid dates.")
    if category:
        qs = qs.filter(category=category)
    if q:
        qs = qs.filter(name__icontains=q)

    operating = qs.exclude(category__in=Expense.INVENTORY_CATEGORIES).aggregate(t=Sum("amount"))["t"] or Decimal("0")
    inventory = qs.filter(category__in=Expense.INVENTORY_CATEGORIES).aggregate(t=Sum("amount"))["t"] or Decimal("0")
    page = Paginator(qs, 30).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "expenses.html", {
        "page": page, "operating": operating, "inventory": inventory,
        "categories": Expense.CATEGORY_CHOICES, "query": params.urlencode(),
        "f": {"start": start, "end": end, "category": category, "q": q},
        "filtered": any([start, end, category, q]),
    })


def expense_add(request):
    form = ExpenseForm(request.POST or None, initial={"date": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        expense = form.save()
        messages.success(request, f"{expense.name} ({inr(expense.amount)}) saved.")
        return redirect("expenses:list")
    return render(request, "form.html", {
        "form": form, "title": "Add expense", "back_url": "expenses:list", "submit": "Save expense",
        "hint": "Milk, tea powder, sugar and other ingredient purchases are kept as stock purchases and are not deducted from profit again. Rent, electricity and other running costs are.",
    })


def expense_edit(request, pk):
    expense = get_object_or_404(Expense, pk=pk)
    form = ExpenseForm(request.POST or None, instance=expense)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Expense updated.")
        return redirect("expenses:list")
    return render(request, "form.html", {
        "form": form, "title": f"Edit {expense.name}", "back_url": "expenses:list", "submit": "Save changes",
    })


@require_POST
def expense_delete(request, pk):
    expense = get_object_or_404(Expense, pk=pk)
    expense.delete()
    messages.success(request, f"{expense.name} deleted.")
    return redirect("expenses:list")
