"""Create the sample cafe setup: categories, stock items, products and recipes.

    python manage.py seed_data            # sample setup (safe to run again)
    python manage.py seed_data --demo     # also add ~10 days of practice sales
"""
import random
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from expenses.models import Expense
from inventory.models import Ingredient, Recipe, RecipeIngredient, Stock
from inventory.services import InsufficientStock, add_stock
from products.models import Product, ProductCategory
from sales.services import record_sale

D = Decimal

# name, kind, unit, min level, cost per unit (₹), opening stock
INGREDIENTS = [
    ("Tea Powder", "raw", "g", 500, "0.40", 5000),
    ("Coffee Powder", "raw", "g", 300, "0.90", 3000),
    ("Milk", "raw", "ml", 5000, "0.06", 30000),
    ("Sugar", "raw", "g", 1000, "0.045", 8000),
    ("Boost Powder", "raw", "g", 300, "0.55", 2000),
    ("Oil", "raw", "ml", 1000, "0.13", 5000),
    ("Samosa", "finished", "pcs", 10, "6.00", 60),
    ("Puffs", "finished", "pcs", 10, "12.00", 40),
]

PRODUCTS = [  # name, category, price
    ("Tea", "Beverages", "15"), ("Coffee", "Beverages", "25"), ("Boost", "Beverages", "20"),
    ("Milk", "Beverages", "15"), ("Black Tea", "Beverages", "12"),
    ("Samosa", "Snacks", "10"), ("Puffs", "Snacks", "20"),
]

RECIPES = {
    "Tea": [("Tea Powder", "10"), ("Milk", "100"), ("Sugar", "10")],
    "Coffee": [("Coffee Powder", "8"), ("Milk", "120"), ("Sugar", "10")],
    "Boost": [("Boost Powder", "20"), ("Milk", "150"), ("Sugar", "5")],
    "Milk": [("Milk", "150")],
    "Black Tea": [("Tea Powder", "8"), ("Sugar", "10")],
    "Samosa": [("Samosa", "1")],
    "Puffs": [("Puffs", "1")],
}


class Command(BaseCommand):
    help = "Create sample categories, stock items, products and recipes."

    def add_arguments(self, parser):
        parser.add_argument("--demo", action="store_true", help="Also create practice sales and expenses.")

    @transaction.atomic
    def handle(self, *args, **opts):
        cats = {n: ProductCategory.objects.get_or_create(name=n)[0] for n in ("Beverages", "Snacks")}

        ings = {}
        for name, kind, unit, minimum, cost, opening in INGREDIENTS:
            ing, created = Ingredient.objects.get_or_create(
                name=name, defaults={"kind": kind, "unit": unit, "min_stock": minimum, "cost_per_unit": D(cost)},
            )
            ings[name] = ing
            if created:
                add_stock(ing, D(opening), note="Opening stock")

        for name, cat, price in PRODUCTS:
            Product.objects.get_or_create(name=name, defaults={"category": cats[cat], "price": D(price)})

        for pname, lines in RECIPES.items():
            recipe, created = Recipe.objects.get_or_create(product=Product.objects.get(name=pname))
            if created:
                for iname, qty in lines:
                    RecipeIngredient.objects.create(recipe=recipe, ingredient=ings[iname], quantity=D(qty))

        self.stdout.write(self.style.SUCCESS("Sample products, stock items and recipes are ready."))

        if opts["demo"]:
            self._demo()

    def _demo(self):
        rng = random.Random(7)
        for ing in Ingredient.objects.all():  # plenty of stock so practice sales are not blocked
            add_stock(ing, ing.stock.quantity * 2, note="Demo restock")
        now = timezone.now()
        products = list(Product.objects.filter(is_active=True))
        made = 0
        for days_ago in range(9, -1, -1):
            for product in products:
                for _ in range(rng.randint(1, 3)):
                    when = now - timedelta(days=days_ago, minutes=rng.randint(0, 600))
                    if when > now:
                        when = now
                    try:
                        record_sale(product, rng.randint(1, 6), when)
                        made += 1
                    except InsufficientStock:
                        pass
        today = timezone.localdate()
        Expense.objects.get_or_create(name="Shop rent", date=today.replace(day=1), defaults={"amount": D("6000"), "category": Expense.RENT})
        Expense.objects.get_or_create(name="Electricity bill", date=today.replace(day=1), defaults={"amount": D("900"), "category": Expense.ELECTRICITY})
        self.stdout.write(self.style.SUCCESS(f"Added {made} practice sales and 2 expenses."))
