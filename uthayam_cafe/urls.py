from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
    path("products/", include("products.urls")),
    path("sales/", include("sales.urls")),
    path("stock/", include("inventory.urls")),
    path("expenses/", include("expenses.urls")),
    path("", include("reports.urls")),
]
