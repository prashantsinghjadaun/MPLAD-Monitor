from django.urls import path

from . import views

app_name = "finance"

urlpatterns = [
    path("expenditures/", views.expenditure_list, name="list"),
    path("expenditures/export/", views.expenditure_export_csv, name="export_csv"),
    path("expenditures/add/", views.expenditure_create, name="create"),
    path("expenditures/<int:pk>/edit/", views.expenditure_update, name="update"),
    path("expenditures/<int:pk>/delete/", views.expenditure_delete, name="delete"),
]
