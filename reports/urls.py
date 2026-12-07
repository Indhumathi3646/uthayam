from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("profit-loss/", views.profit_loss, name="profit_loss"),
    path("reports/", views.reports, name="reports"),
]
