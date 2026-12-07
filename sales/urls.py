from django.urls import path

from . import views

app_name = "sales"

urlpatterns = [
    path("", views.sales_page, name="index"),
    path("add/", views.add_sale, name="add"),
    path("item/<int:pk>/undo/", views.undo_sale, name="undo"),
]
