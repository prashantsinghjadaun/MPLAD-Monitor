from django.contrib import admin

from .models import ProgressUpdate, Project


class ProgressUpdateInline(admin.TabularInline):
    """Shows a project's progress history inside the project's admin page."""
    model = ProgressUpdate
    extra = 0


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("name", "district", "state", "allocated_budget", "status",
                    "progress_percentage", "expected_completion_date")
    list_filter = ("status", "state", "implementing_agency")
    search_fields = ("name", "location", "district", "implementing_agency")
    date_hierarchy = "start_date"
    inlines = [ProgressUpdateInline]


@admin.register(ProgressUpdate)
class ProgressUpdateAdmin(admin.ModelAdmin):
    list_display = ("project", "progress_percentage", "update_date", "updated_by")
    list_filter = ("update_date",)
    search_fields = ("project__name", "remarks")
