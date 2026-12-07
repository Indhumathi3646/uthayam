from django.contrib import admin

from .models import Ingredient, Recipe, RecipeIngredient, Stock, StockTransaction, Wastage


@admin.register(Ingredient)
class IngredientAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "unit", "min_stock", "cost_per_unit", "is_active")
    list_filter = ("kind", "is_active")
    search_fields = ("name",)


@admin.register(Stock)
class StockAdmin(admin.ModelAdmin):
    list_display = ("ingredient", "quantity")


class RecipeIngredientInline(admin.TabularInline):
    model = RecipeIngredient
    extra = 1


@admin.register(Recipe)
class RecipeAdmin(admin.ModelAdmin):
    list_display = ("product",)
    inlines = [RecipeIngredientInline]


@admin.register(StockTransaction)
class StockTransactionAdmin(admin.ModelAdmin):
    list_display = ("date", "ingredient", "tx_type", "quantity", "unit_cost", "note")
    list_filter = ("tx_type", "ingredient")
    date_hierarchy = "date"


@admin.register(Wastage)
class WastageAdmin(admin.ModelAdmin):
    list_display = ("date", "ingredient", "quantity", "cost", "reason")
