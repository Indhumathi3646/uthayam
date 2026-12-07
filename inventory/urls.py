from django.urls import path

from . import views

app_name = "inventory"

urlpatterns = [
    path("", views.stock_list, name="stock"),
    path("item/add/", views.ingredient_add, name="item_add"),
    path("item/<int:pk>/edit/", views.ingredient_edit, name="item_edit"),
    path("item/<int:pk>/delete/", views.ingredient_delete, name="item_delete"),
    path("add/", views.add_stock, name="add_stock"),
    path("<int:pk>/update/", views.update_stock, name="update_stock"),
    path("<int:pk>/remove/", views.remove_stock, name="remove_stock"),
    path("<int:pk>/wastage/", views.wastage, name="wastage"),
    path("history/", views.stock_history, name="history"),
    path("recipes/", views.recipe_list, name="recipes"),
    path("recipes/<int:product_id>/edit/", views.recipe_edit, name="recipe_edit"),
]
