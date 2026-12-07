from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("settings/", views.settings_page, name="settings"),
    path("settings/category/<int:pk>/delete/", views.category_delete, name="category_delete"),
    path("settings/reset/", views.reset_data, name="reset"),
    path("settings/backup/", views.backup_database, name="backup"),
]
