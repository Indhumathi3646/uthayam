from django.contrib import admin

from .models import Expense


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("date", "name", "category", "amount")
    list_filter = ("category",)
    date_hierarchy = "date"
