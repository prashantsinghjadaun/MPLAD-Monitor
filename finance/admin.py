from django.contrib import admin

from .models import Expenditure


@admin.register(Expenditure)
class ExpenditureAdmin(admin.ModelAdmin):
    list_display = ("project", "amount", "expenditure_date", "category", "vendor_name", "bill_number")
    list_filter = ("category", "expenditure_date")
    search_fields = ("vendor_name", "bill_number", "project__name")
