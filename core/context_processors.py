from django.conf import settings
from django.utils import timezone

from inventory.services import alert_stocks

NAV_PREFIXES = [
    ("/stock/recipes", "recipes"),
    ("/stock", "stock"),
    ("/sales", "sales"),
    ("/products", "products"),
    ("/expenses", "expenses"),
    ("/profit-loss", "profit_loss"),
    ("/reports", "reports"),
    ("/settings", "settings"),
]


def cafe(request):
    path = request.path
    active = "dashboard" if path == "/" else ""
    for prefix, key in NAV_PREFIXES:
        if path.startswith(prefix):
            active = key
            break
    return {
        "CAFE_NAME": settings.CAFE_NAME,
        "nav_active": active,
        "alert_count": len(alert_stocks()),
        "today": timezone.localdate(),
    }
