"""All stock-changing logic lives here so every change is atomic and recorded."""
from decimal import Decimal

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import Ingredient, Stock, StockTransaction, Wastage

ZERO = Decimal("0")

# (stock unit, entered unit) -> multiply entered quantity by this to get stock units
UNIT_FACTORS = {
    ("g", "g"): Decimal("1"), ("g", "kg"): Decimal("1000"),
    ("kg", "kg"): Decimal("1"), ("kg", "g"): Decimal("0.001"),
    ("ml", "ml"): Decimal("1"), ("ml", "l"): Decimal("1000"),
    ("l", "l"): Decimal("1"), ("l", "ml"): Decimal("0.001"),
    ("pcs", "pcs"): Decimal("1"),
}


class InsufficientStock(Exception):
    """Raised when a sale/removal would push stock below zero."""

    def __init__(self, shortages):
        self.shortages = shortages  # list of (name, unit, needed, available)
        parts = [f"{n}: need {_fmt(need)} {u}, have {_fmt(have)} {u}" for n, u, need, have in shortages]
        super().__init__("Not enough stock - " + "; ".join(parts))


def _fmt(value):
    text = format(Decimal(value).normalize(), "f")
    return text


def _locked_stock(ingredient):
    stock, _ = Stock.objects.select_for_update().get_or_create(ingredient=ingredient)
    return stock


@transaction.atomic
def add_stock(ingredient, quantity, *, total_cost=None, date=None, note=""):
    """Add purchased stock. If total_cost is given, update the average cost per unit."""
    quantity = Decimal(quantity)
    stock = _locked_stock(ingredient)
    if total_cost is not None and quantity > 0:
        total_cost = Decimal(total_cost)
        old_value = stock.quantity * ingredient.cost_per_unit
        new_cost = (old_value + total_cost) / (stock.quantity + quantity)
        ingredient.cost_per_unit = new_cost.quantize(Decimal("0.0001"))
        ingredient.save(update_fields=["cost_per_unit"])
        unit_cost = (total_cost / quantity).quantize(Decimal("0.0001"))
    else:
        unit_cost = ingredient.cost_per_unit
    stock.quantity += quantity
    stock.save(update_fields=["quantity"])
    return StockTransaction.objects.create(
        ingredient=ingredient, tx_type=StockTransaction.PURCHASE, quantity=quantity,
        unit_cost=unit_cost, date=date or timezone.localdate(), note=note,
    )


@transaction.atomic
def set_stock(ingredient, new_quantity, *, date=None, note=""):
    """Stock-take: set the counted quantity. Records the difference."""
    new_quantity = Decimal(new_quantity)
    stock = _locked_stock(ingredient)
    delta = new_quantity - stock.quantity
    if delta == 0:
        return None
    stock.quantity = new_quantity
    stock.save(update_fields=["quantity"])
    return StockTransaction.objects.create(
        ingredient=ingredient, tx_type=StockTransaction.ADJUST, quantity=delta,
        unit_cost=ingredient.cost_per_unit, date=date or timezone.localdate(),
        note=note or "Stock count updated",
    )


@transaction.atomic
def remove_stock(ingredient, quantity, *, date=None, note=""):
    quantity = Decimal(quantity)
    stock = _locked_stock(ingredient)
    if quantity > stock.quantity:
        raise InsufficientStock([(ingredient.name, ingredient.unit, quantity, stock.quantity)])
    stock.quantity -= quantity
    stock.save(update_fields=["quantity"])
    return StockTransaction.objects.create(
        ingredient=ingredient, tx_type=StockTransaction.REMOVE, quantity=-quantity,
        unit_cost=ingredient.cost_per_unit, date=date or timezone.localdate(), note=note,
    )


@transaction.atomic
def record_wastage(ingredient, quantity, *, reason="", date=None):
    quantity = Decimal(quantity)
    stock = _locked_stock(ingredient)
    if quantity > stock.quantity:
        raise InsufficientStock([(ingredient.name, ingredient.unit, quantity, stock.quantity)])
    date = date or timezone.localdate()
    stock.quantity -= quantity
    stock.save(update_fields=["quantity"])
    cost = (quantity * ingredient.cost_per_unit).quantize(Decimal("0.01"))
    waste = Wastage.objects.create(ingredient=ingredient, quantity=quantity, cost=cost, reason=reason, date=date)
    StockTransaction.objects.create(
        ingredient=ingredient, tx_type=StockTransaction.WASTAGE, quantity=-quantity,
        unit_cost=ingredient.cost_per_unit, date=date, note=reason or "Wastage",
    )
    return waste


def recipe_lines(product):
    recipe = getattr(product, "recipe", None)  # no recipe -> AttributeError subclass -> None
    if recipe is None:
        return []
    if "items" in getattr(recipe, "_prefetched_objects_cache", {}):
        return list(recipe.items.all())
    return list(recipe.items.select_related("ingredient"))


@transaction.atomic
def consume_for_sale(product, quantity, sale_item, when=None):
    """Reduce stock for `quantity` of `product` per its recipe.

    Returns the cost of goods consumed. Raises InsufficientStock (nothing is
    changed) if any ingredient would go negative. Products without a recipe
    consume nothing.
    """
    lines = recipe_lines(product)
    if not lines:
        return ZERO
    ids = [line.ingredient_id for line in lines]
    for ingredient in {line.ingredient for line in lines}:
        Stock.objects.get_or_create(ingredient=ingredient)
    stocks = {s.ingredient_id: s for s in Stock.objects.select_for_update().filter(ingredient_id__in=ids)}

    shortages = []
    for line in lines:
        need = line.quantity * quantity
        have = stocks[line.ingredient_id].quantity
        if have < need:
            shortages.append((line.ingredient.name, line.ingredient.unit, need, have))
    if shortages:
        raise InsufficientStock(shortages)

    day = timezone.localdate(when) if when else timezone.localdate()
    total = ZERO
    for line in lines:
        need = line.quantity * quantity
        stock = stocks[line.ingredient_id]
        stock.quantity -= need
        stock.save(update_fields=["quantity"])
        unit_cost = line.ingredient.cost_per_unit
        total += need * unit_cost
        StockTransaction.objects.create(
            ingredient=line.ingredient, tx_type=StockTransaction.USAGE, quantity=-need,
            unit_cost=unit_cost, date=day, sale_item=sale_item,
            note=f"Sold {quantity} x {product.name}",
        )
    return total.quantize(Decimal("0.0001"))


@transaction.atomic
def restore_for_sale_item(sale_item):
    """Undo stock usage of a sale item (used when a sale entry is removed)."""
    for tx in list(sale_item.stock_transactions.filter(tx_type=StockTransaction.USAGE)):
        stock = _locked_stock(tx.ingredient)
        stock.quantity += -tx.quantity
        stock.save(update_fields=["quantity"])
        StockTransaction.objects.create(
            ingredient=tx.ingredient, tx_type=StockTransaction.REVERSAL, quantity=-tx.quantity,
            unit_cost=tx.unit_cost, date=tx.date,
            note=f"Sale removed: {sale_item.quantity} x {sale_item.product_name}",
        )


def alert_stocks():
    """Active items at/below their minimum level; out-of-stock first."""
    qs = (
        Stock.objects.select_related("ingredient")
        .filter(ingredient__is_active=True, quantity__lte=F("ingredient__min_stock"))
        .order_by("quantity", "ingredient__name")
    )
    return list(qs)


def max_servings(product):
    """How many of `product` current stock can make (None = no recipe, unlimited)."""
    lines = recipe_lines(product)
    if not lines:
        return None
    best = None
    for line in lines:
        have = getattr(line.ingredient, "stock", None)
        have = have.quantity if have else ZERO
        possible = int(have // line.quantity)
        best = possible if best is None else min(best, possible)
    return best
