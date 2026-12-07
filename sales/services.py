from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from inventory.services import consume_for_sale, restore_for_sale_item

from .models import Sale, SaleItem


@transaction.atomic
def record_sale(product, quantity, when=None):
    """Save a sale at today's price and reduce stock. All-or-nothing.

    Raises inventory.services.InsufficientStock (and saves nothing) if stock would go negative.
    """
    when = when or timezone.now()
    sale = Sale.objects.create(created_at=when)
    item = SaleItem.objects.create(
        sale=sale, product=product, product_name=product.name,
        unit_price=product.price, quantity=quantity, total=product.price * quantity,
    )
    item.cost = consume_for_sale(product, quantity, item, when)
    item.save(update_fields=["cost"])
    return item


@transaction.atomic
def remove_sale_item(item):
    """Delete a wrongly entered sale and give its stock back."""
    sale = item.sale
    restore_for_sale_item(item)
    item.delete()
    if not sale.items.exists():
        sale.delete()
