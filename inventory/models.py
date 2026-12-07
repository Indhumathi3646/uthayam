from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class Ingredient(models.Model):
    """Anything held in stock: a raw material (milk) or a finished item (samosa)."""

    RAW = "raw"
    FINISHED = "finished"
    KIND_CHOICES = [(RAW, "Raw material"), (FINISHED, "Finished item")]
    UNIT_CHOICES = [
        ("g", "grams"), ("kg", "kg"), ("ml", "ml"), ("l", "litres"), ("pcs", "pieces"),
    ]

    name = models.CharField(max_length=80, unique=True)
    kind = models.CharField("Type", max_length=10, choices=KIND_CHOICES, default=RAW)
    unit = models.CharField(max_length=5, choices=UNIT_CHOICES, default="g")
    min_stock = models.DecimalField(
        "Minimum stock level", max_digits=12, decimal_places=3, default=0,
        validators=[MinValueValidator(Decimal("0"))],
        help_text="You get a low-stock alert when stock falls to this level or below.",
    )
    cost_per_unit = models.DecimalField(
        "Cost per unit (₹)", max_digits=12, decimal_places=4, default=0,
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Cost of ONE unit (e.g. ₹ per gram). Updated automatically when you add stock with a price.",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["kind", "name"]

    def __str__(self):
        return f"{self.name} ({self.get_unit_display()})"

    def save(self, *args, **kwargs):
        creating = self.pk is None
        super().save(*args, **kwargs)
        if creating:
            Stock.objects.get_or_create(ingredient=self)


class Stock(models.Model):
    """Current quantity on hand for an ingredient."""

    ingredient = models.OneToOneField(Ingredient, on_delete=models.CASCADE, related_name="stock")
    quantity = models.DecimalField(max_digits=14, decimal_places=3, default=0)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(quantity__gte=0), name="stock_never_negative"),
        ]

    def __str__(self):
        return f"{self.ingredient.name}: {self.quantity}"

    @property
    def status(self):
        if self.quantity <= 0:
            return "out"
        if self.quantity <= self.ingredient.min_stock:
            return "low"
        return "ok"


class StockTransaction(models.Model):
    PURCHASE = "purchase"
    USAGE = "usage"
    REVERSAL = "reversal"
    ADJUST = "adjust"
    REMOVE = "remove"
    WASTAGE = "wastage"
    TYPE_CHOICES = [
        (PURCHASE, "Stock added"),
        (USAGE, "Used in sales"),
        (REVERSAL, "Sale removed (stock returned)"),
        (ADJUST, "Stock count updated"),
        (REMOVE, "Stock removed"),
        (WASTAGE, "Wastage"),
    ]

    ingredient = models.ForeignKey(Ingredient, on_delete=models.CASCADE, related_name="transactions")
    tx_type = models.CharField(max_length=10, choices=TYPE_CHOICES)
    quantity = models.DecimalField(
        "Change in stock", max_digits=14, decimal_places=3,
        help_text="Positive adds stock, negative reduces it.",
    )
    unit_cost = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    date = models.DateField(default=timezone.localdate, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    note = models.CharField(max_length=200, blank=True)
    sale_item = models.ForeignKey(
        "sales.SaleItem", null=True, blank=True, on_delete=models.SET_NULL, related_name="stock_transactions"
    )

    class Meta:
        ordering = ["-date", "-created_at", "-id"]

    def __str__(self):
        return f"{self.ingredient.name} {self.quantity:+} ({self.tx_type})"


class Wastage(models.Model):
    ingredient = models.ForeignKey(Ingredient, on_delete=models.CASCADE, related_name="wastages")
    quantity = models.DecimalField(max_digits=14, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))])
    cost = models.DecimalField("Cost lost (₹)", max_digits=12, decimal_places=2, default=0)
    reason = models.CharField(max_length=200, blank=True)
    date = models.DateField(default=timezone.localdate, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        constraints = [
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="wastage_qty_positive"),
        ]

    def __str__(self):
        return f"{self.ingredient.name} wasted {self.quantity}"


class Recipe(models.Model):
    """What one unit of a product uses from stock."""

    product = models.OneToOneField("products.Product", on_delete=models.CASCADE, related_name="recipe")

    def __str__(self):
        return f"Recipe for {self.product.name}"


class RecipeIngredient(models.Model):
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name="items")
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT, related_name="recipe_lines")
    quantity = models.DecimalField(
        "Quantity per 1 item", max_digits=12, decimal_places=3,
        validators=[MinValueValidator(Decimal("0.001"))],
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["recipe", "ingredient"], name="one_line_per_ingredient"),
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="recipe_qty_positive"),
        ]

    def __str__(self):
        return f"{self.quantity} {self.ingredient.unit} {self.ingredient.name}"
