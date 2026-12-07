from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class Expense(models.Model):
    # Inventory purchases are tracked here for your records but are NOT running
    # costs: profit uses the cost of ingredients actually consumed by sales.
    MILK = "milk"
    TEA = "tea"
    SUGAR = "sugar"
    INVENTORY = "inventory"
    ELECTRICITY = "electricity"
    RENT = "rent"
    OTHER = "other"
    CATEGORY_CHOICES = [
        (MILK, "Milk Purchase"),
        (TEA, "Tea Powder Purchase"),
        (SUGAR, "Sugar Purchase"),
        (INVENTORY, "Other Ingredient / Stock Purchase"),
        (ELECTRICITY, "Electricity Bill"),
        (RENT, "Shop Rent"),
        (OTHER, "Other Expenses"),
    ]
    INVENTORY_CATEGORIES = (MILK, TEA, SUGAR, INVENTORY)

    name = models.CharField("Expense name", max_length=100)
    amount = models.DecimalField("Amount (₹)", max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    category = models.CharField(max_length=12, choices=CATEGORY_CHOICES, default=OTHER)
    date = models.DateField(default=timezone.localdate, db_index=True)
    description = models.CharField(max_length=250, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="expense_amount_positive"),
        ]

    def __str__(self):
        return f"{self.name} ₹{self.amount}"

    @property
    def is_inventory(self):
        return self.category in self.INVENTORY_CATEGORIES

    @classmethod
    def operating(cls):
        """Expenses that count against profit."""
        return cls.objects.exclude(category__in=cls.INVENTORY_CATEGORIES)
