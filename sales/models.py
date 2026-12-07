from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class Sale(models.Model):
    """One 'Add Sale' action. No customer details, no invoice."""

    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"Sale #{self.pk} on {timezone.localtime(self.created_at):%d %b %Y %H:%M}"


class SaleItem(models.Model):
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="items")
    # SET_NULL: deleting a product never deletes its sales history
    product = models.ForeignKey("products.Product", null=True, blank=True, on_delete=models.SET_NULL, related_name="sale_items")
    product_name = models.CharField(max_length=80)
    unit_price = models.DecimalField("Selling price at the time (₹)", max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    total = models.DecimalField(max_digits=12, decimal_places=2)
    cost = models.DecimalField(
        "Cost of goods used (₹)", max_digits=12, decimal_places=4, default=0,
        help_text="Cost of stock consumed by this sale, fixed at the time of sale.",
    )

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(quantity__gte=1), name="saleitem_qty_min_1"),
            models.CheckConstraint(condition=models.Q(unit_price__gte=0), name="saleitem_price_nonneg"),
        ]

    def __str__(self):
        return f"{self.quantity} x {self.product_name}"

    @property
    def profit(self):
        return self.total - self.cost
